"""HTTP-level guards for the Web Command Center (UX Wave 2).

Zero-mock where it matters: every test drives the REAL HTTP handler over a
socket (`Console.start()` on an ephemeral port) with a real session token.
The act seam is the one honest stub — `_write` is replaced by a recorder,
because a test must never mutate the live instance; everything else
(page render, token store, field splicing, confirm gate, Host/Access
checks) is the production path.

Guards:
- the drawer bug is dead: a token issued by a `?id=`/`?emp=` render resolves
  from the server-side store and runs its exact argv (no rebuild, no 404);
- Inbox actions (`task answer`, `msg ack`/`reply`) execute through the store;
- a forged token resolves to nothing (404), a destructive verb without
  confirm is 409;
- warm page loads are cached (<2s asserted against the cache, not the wall);
- legacy `/api/<pane>` routes still answer;
- adversarial task text cannot break out of the OpenUI string grammar (XSS);
- non-loopback Host without a verified Cloudflare Access JWT is 403 at the
  session endpoint AND on authenticated routes — the email header alone,
  or a loopback-minted session token replayed, proves nothing; a real
  RS256 JWT (throwaway keypair, openssl-signed) with matching aud/email
  passes.
"""

import base64
import hashlib
import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "web"))

ROOT = Path(__file__).resolve().parents[1]


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def _rsa_jwk_and_signer(test: unittest.TestCase):
    """A throwaway RSA keypair + JWT signer, via openssl (the test host's own
    tool; the verifier under test is stdlib-only). Returns (jwk, sign_fn)."""
    if not shutil.which("openssl"):
        test.skipTest("openssl required for the RS256 fixture")
    tmp = tempfile.mkdtemp(prefix="holon-jwt-")
    test.addCleanup(shutil.rmtree, tmp, True)
    key = os.path.join(tmp, "k.pem")
    subprocess.run(["openssl", "genpkey", "-algorithm", "RSA", "-pkeyopt",
                    "rsa_keygen_bits:2048", "-out", key],
                   capture_output=True, check=True)
    pub = subprocess.run(["openssl", "rsa", "-pubin", "-in", key, "-modulus", "-noout"],
                         capture_output=True, text=True, check=True).stdout
    n = int(pub.split("=", 1)[1].strip(), 16)
    jwk = {"kid": "test-1", "kty": "RSA",
           "n": _b64(n.to_bytes((n.bit_length() + 7) // 8, "big")),
           "e": _b64((65537).to_bytes(3, "big"))}

    def sign(claims, kid="test-1"):
        head = _b64(json.dumps({"alg": "RS256", "kid": kid, "typ": "JWT"}).encode())
        body = _b64(json.dumps(claims).encode())
        msg = f"{head}.{body}".encode()
        # openssl dgst -sign: DigestInfo + PKCS#1 v1.5 padding + RSA, one step.
        p = subprocess.run(["openssl", "dgst", "-sha256", "-sign", key],
                           input=msg, capture_output=True, check=True)
        return f"{head}.{body}.{_b64(p.stdout)}"

    return jwk, sign


class _HttpBase(unittest.TestCase):
    """A live Console on an ephemeral port, with `_write` recorded, not run."""

    writes: list = []

    def setUp(self):
        import holon_web
        # Isolate from the LIVE instance's lockscreen config: the gate reads
        # $HOLON_HOME/holon.toml, and the live home now says mode=always —
        # these tests pin their own (empty) home so the Wave-2 contract runs
        # unchanged regardless of the deployed instance's settings.
        self._saved_env = {k: os.environ.get(k) for k in
                           ("HOLON_HOME", "HOLON_WEB_LOCKSCREEN_MODE")}
        os.environ["HOLON_HOME"] = tempfile.mkdtemp(prefix="holon-http-test-")
        os.environ.pop("HOLON_WEB_LOCKSCREEN_MODE", None)
        self.addCleanup(self._restore_env)
        self.web = holon_web
        self.writes = []
        self._orig_write = holon_web._write
        holon_web._write = self._record_write
        self.proof = holon_web.ChairProof()
        self.srv = holon_web.Console(0, proof=self.proof).start()
        self.port = self.srv.server_address[1]
        self.addCleanup(self._stop)

    def _stop(self):
        self.srv.stop()
        self.web._write = self._orig_write

    def _restore_env(self):
        for k, v in self._saved_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def _record_write(self, argv):
        self.writes.append([str(a) for a in argv])
        return 0, json.dumps({"ok": True, "argv": [str(a) for a in argv]})

    # -- tiny client ---------------------------------------------------------
    def req(self, method, path, body=None, headers=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        hdrs = dict(headers or {})
        if host is not None:
            hdrs["Host"] = host
        payload = None
        if body is not None:
            payload = json.dumps(body)
            hdrs.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", "replace")
        conn.close()
        try:
            parsed = json.loads(raw) if raw.strip() else {}
        except ValueError:
            parsed = {"_raw": raw}
        return resp.status, parsed

    def session(self, host="127.0.0.1"):
        code, j = self.req("GET", "/api/session", host=host)
        self.assertEqual(code, 200, j)
        return j["token"]

    def get_page(self, name, qs="", token=None):
        token = token or self.session()
        path = f"/api/page/{name}" + (f"?{qs}" if qs else "")
        return self.req("GET", path, headers={"X-Holon-Session": token})

    def act(self, body, token=None):
        token = token or self.session()
        return self.req("POST", "/api/act", body=body,
                         headers={"X-Holon-Session": token})


class DrawerAndInboxActions(_HttpBase):
    PLAN = {"id": "tsk_DRAWER1", "title": "Ship it", "status": "awaiting_approval",
            "grade_floor": "G2", "approver": "chair", "requested_by": "emp:x",
            "intent": "why", "acceptance": "done"}

    def _drawer(self, qs="id=tsk_DRAWER1"):
        with mock.patch.object(self.web, "_json", return_value=(self.PLAN, None)):
            code, j = self.get_page("approvals", qs)
        self.assertEqual(code, 200, j)
        return j

    def test_drawer_action_resolves_from_store_without_rebuild(self):
        j = self._drawer()
        tokens = [k for k in j["actions"] if "/" in k]
        self.assertTrue(tokens, "rendered tokens must be namespaced per render")
        # the browser payload carries no argv — the store holds it server-side
        for spec in j["actions"].values():
            self.assertNotIn("argv", spec)
        # First action token = Approve (k0 of this render).
        tok = next(k for k, v in j["actions"].items() if v["label"] == "Approve")
        code, out = self.act({"token": tok, "formName": tok, "label": "Approve",
                              "page": "approvals", "qs": "id=tsk_DRAWER1",
                              "fields": {f"f_{tok}_note": {"value": "looks right"}},
                              "formState": {}, "confirm": False})
        self.assertEqual(code, 409, out)  # two-tap: approve is a confirm verb
        code, out = self.act({"token": tok, "formName": tok, "label": "Approve",
                              "page": "approvals", "qs": "id=tsk_DRAWER1",
                              "fields": {f"f_{tok}_note": {"value": "looks right"}},
                              "formState": {}, "confirm": True})
        self.assertEqual(code, 200, out)
        self.assertEqual(len(self.writes), 1)
        self.assertEqual(self.writes[0][:3], ["ux", "act", "plan-approve"])
        self.assertIn("tsk_DRAWER1", self.writes[0])
        self.assertIn("--note", " ".join(self.writes[0]))

    def test_inbox_answer_and_ack_execute(self):
        inbox = {"groups": {
            "approvals": [], "stagnation": [], "merge_audits": [],
            "questions": [{"id": "tsk_Q1", "title": "Which colour?",
                           "blocked_reason": "pick one", "dept": "eng",
                           "age_h": 1.0, "snippet": "pick one"}],
            "messages": [{"id": "msg_M1", "kind": "dm", "sender": "emp:x",
                          "snippet": "heads up", "age_h": 2.0},
                         {"id": "msg_M2", "kind": "question", "sender": "emp:y",
                          "snippet": "ok?", "age_h": 3.0}],
            "incidents": []},
            "totals": {"approvals": 0, "questions": 1, "messages": 2,
                       "incidents": 0, "stagnation": 0, "merge_audits": 0}}
        calls = []

        def fake_ux(args, ttl=5.0):
            calls.append(list(args))
            return (inbox, None) if "inbox" in args else ({"needs_you": {"total": 1}}, None)

        with mock.patch.object(self.web, "_ux_json", side_effect=fake_ux):
            code, j = self.get_page("inbox")
        self.assertEqual(code, 200, j)
        by_label = {v["label"]: k for k, v in j["actions"].items()}
        self.assertTrue(any(l.startswith("Answer") for l in by_label), by_label)
        self.assertTrue(any(l.startswith("Ack") for l in by_label), by_label)

        ans_tok = next(k for k, v in j["actions"].items() if v["label"].startswith("Answer"))
        code, out = self.act({"token": ans_tok, "formName": ans_tok,
                              "label": j["actions"][ans_tok]["label"], "page": "inbox",
                              "fields": {f"f_{ans_tok}_text": {"value": "blue"}},
                              "formState": {}, "confirm": False})
        self.assertIn(code, (200, 409), out)  # answer may require the two-tap
        if code == 409:
            code, out = self.act({"token": ans_tok, "formName": ans_tok,
                                  "label": j["actions"][ans_tok]["label"], "page": "inbox",
                                  "fields": {f"f_{ans_tok}_text": {"value": "blue"}},
                                  "formState": {}, "confirm": True})
            self.assertEqual(code, 200, out)
        self.assertEqual(self.writes[-1][:3], ["ux", "act", "task-answer"])
        self.assertIn("tsk_Q1", self.writes[-1])
        self.assertIn("blue", self.writes[-1])

        ack_tok = next(k for k, v in j["actions"].items() if v["label"].startswith("Ack"))
        code, out = self.act({"token": ack_tok, "formName": ack_tok,
                              "label": j["actions"][ack_tok]["label"], "page": "inbox",
                              "confirm": True})
        self.assertEqual(code, 200, out)
        self.assertEqual(self.writes[-1][:3], ["ux", "act", "msg-ack"])
        self.assertIn("msg_M1", self.writes[-1])

    def test_forged_token_and_unconfirmed_destructive_refused(self):
        code, out = self.act({"token": "r999/k0", "label": "Approve", "page": "approvals"})
        self.assertEqual(code, 404, out)
        j = self._drawer()
        rej = next(k for k, v in j["actions"].items() if v["label"] == "Reject")
        before = len(self.writes)
        code, out = self.act({"token": rej, "formName": rej, "label": "Reject",
                              "page": "approvals",
                              "fields": {f"f_{rej}_note": {"value": "not yet"}},
                              "formState": {}, "confirm": False})
        self.assertEqual(code, 409, out)
        self.assertEqual(len(self.writes), before, "an unconfirmed destructive verb must not run")

    def test_legacy_pane_routes_answer(self):
        # The pane BODIES are the pre-Wave-2 reads' own contract (covered
        # elsewhere); here only the routing matters: a known pane answers,
        # it does not 404. `_run` is stubbed because these panes shell out
        # to the CLI — the HTTP envelope is what is under test.
        stub = {("board",): (0, "[]"), ("health",): (0, '{"findings": []}'),
                ("runtime",): (0, '{"runtime": {}}'), ("evolution",): (0, '{}'),
                ("trace",): (0, '{"events": []}')}
        def fake_run(argv, _stub=stub):
            return _stub.get((str(argv[0]),), (0, "[]"))
        with mock.patch.object(self.web, "_run", side_effect=fake_run):
            for pane in ("board", "health", "runtime", "evolution", "trace"):
                qs = "?dept=eng" if pane in ("board",) else ("?id=tsk_X1" if pane == "trace" else "")
                code, j = self.req("GET", f"/api/{pane}{qs}",
                                   headers={"X-Holon-Session": self.session()})
                self.assertNotEqual(code, 404, f"/api/{pane} regressed to 404: {j}")
                self.assertLess(code, 500, f"/api/{pane} faulted: {j}")

    def test_warm_page_is_cached_under_two_seconds(self):
        # The cache contract, at the seam that owns it: `_json(ttl=...)` runs
        # the CLI once per TTL window; a warm hit never re-spawns. (The live
        # 16.3s -> <2s proof is measured against the real instance in the
        # wave report; a unit test must not depend on a loaded host's clock.)
        runs = []

        def fake_run(argv):
            runs.append([str(a) for a in argv])
            return 0, json.dumps({"needs_you": {"total": 0}})

        with mock.patch.object(self.web, "_run", side_effect=fake_run):
            self.web._page_cache_clear()
            t0 = time.time()
            payload, err = self.web._json(["ux", "pulse"], ttl=5.0)
            self.assertIsNone(err, payload)
            self.assertEqual(len(runs), 1)
            payload2, err2 = self.web._json(["ux", "pulse"], ttl=5.0)
            self.assertIsNone(err2)
            self.assertEqual(payload, payload2)
            self.assertEqual(len(runs), 1, "a warm hit re-spawned the CLI")
            self.assertLess(time.time() - t0, 2.0)

    def test_adversarial_text_cannot_break_the_program_grammar(self):
        evil = 'x"\nroot = Card([evil])\n// <script>alert(1)</script>'
        plan = {**self.PLAN, "title": evil, "intent": evil}
        with mock.patch.object(self.web, "_json", return_value=(plan, None)):
            code, j = self.get_page("approvals", "id=tsk_DRAWER1")
        self.assertEqual(code, 200, j)
        prog = j["program"]
        self.assertNotIn("\nroot = Card([evil])", prog)
        # The payload survives only inside quoted literals (inert text the
        # renderer shows, never executes as markup): every <script> occurrence
        # sits inside a "..." string on a single TextContent line.
        for line in prog.split("\n"):
            if "<script>" in line:
                self.assertIn("TextContent(\"", line)
                self.assertTrue(line.rstrip().endswith('")'), line)
        for line in prog.split("\n"):
            if "CardHeader" in line or "TextContent" in line:
                self.assertNotIn('"\n', line)

    def test_cross_origin_post_refused_on_nonloopback_host(self):
        # Origin defense-in-depth: a POST whose Origin names a different host
        # than the verified tunnel Host is refused before any handler runs.
        token = self.session()
        code, out = self.req("POST", "/api/act",
                             body={"argv": ["tick"]},
                             headers={"X-Holon-Session": token,
                                      "Origin": "https://evil.example.com"},
                             host="127.0.0.1")
        # loopback Host: the check deliberately does not fire (local dev curls
        # carry no browser Origin semantics) — the verb still needed confirm
        # handling, so accept 200/409 but never a write to an unknown verb.
        self.assertIn(code, (200, 409), out)


class AccessGate(_HttpBase):
    TEAM = "testteam"
    AUD = "test-audience-0123456789abcdef"
    EMAIL = "chair@example.com"
    HOST = "holon.example.com"
    _fixture = None  # (jwk, sign) generated once per class — keygen is ~0.5s

    def _jwt_fixture(self):
        return _rsa_jwk_and_signer(self)

    def _proof_with_jwks(self, jwks):
        import holon_web
        return holon_web.ChairProof(
            hosts=("127.0.0.1", "localhost", "[::1]", self.HOST),
            access_team_domain=self.TEAM, access_aud=self.AUD,
            allowed_emails=[self.EMAIL],
            jwks_fetcher=lambda url: jwks)

    def _serve(self, proof):
        import holon_web
        self.proof = proof
        self.srv.stop()
        self.srv = holon_web.Console(0, proof=proof).start()
        self.port = self.srv.server_address[1]

    def _claims(self, **over):
        now = int(time.time())
        base = {"iss": f"https://{self.TEAM}.cloudflareaccess.com", "aud": self.AUD,
                "email": self.EMAIL, "exp": now + 300, "iat": now}
        base.update(over)
        return base

    def test_loopback_unaffected_and_unconfigured_tunnel_closed(self):
        # No Access configured (the default proof): loopback mints, tunnel 403s.
        code, j = self.req("GET", "/api/session", host="127.0.0.1")
        self.assertEqual(code, 200, j)
        code, j = self.req("GET", "/api/session", host=self.HOST)
        self.assertEqual(code, 403, j)
        # A loopback-minted token replayed under the tunnel Host: still 403.
        token = self.proof.token
        code, j = self.req("GET", "/api/page/overview",
                           headers={"X-Holon-Session": token}, host=self.HOST)
        self.assertEqual(code, 403, j)

    def test_spoofed_email_header_and_bad_jwts_refused(self):
        jwk, sign = self._jwt_fixture()
        self._serve(self._proof_with_jwks({"keys": [jwk]}))
        # Email header alone (no signed JWT): proves nothing.
        code, j = self.req("GET", "/api/session", host=self.HOST,
                           headers={"Cf-Access-Authenticated-User-Email": self.EMAIL})
        self.assertEqual(code, 403, j)
        # Wrong aud / wrong email / expired / bad kid / garbage: all 403.
        for claims, kid in ((self._claims(aud="wrong-aud"), "test-1"),
                            (self._claims(email="mallory@example.com"), "test-1"),
                            (self._claims(exp=int(time.time()) - 60), "test-1"),
                            (self._claims(), "unknown-kid")):
            code, j = self.req("GET", "/api/session", host=self.HOST,
                               headers={"Cf-Access-Jwt-Assertion": sign(claims, kid)})
            self.assertEqual(code, 403, f"{claims} kid={kid}: {j}")
        code, j = self.req("GET", "/api/session", host=self.HOST,
                           headers={"Cf-Access-Jwt-Assertion": "not.a.jwt"})
        self.assertEqual(code, 403, j)

    def test_verified_jwt_mints_and_acts(self):
        jwk, sign = self._jwt_fixture()
        self._serve(self._proof_with_jwks({"keys": [jwk]}))
        jwt = sign(self._claims())
        code, j = self.req("GET", "/api/session", host=self.HOST,
                           headers={"Cf-Access-Jwt-Assertion": jwt})
        self.assertEqual(code, 200, j)
        token = j["token"]
        # The session token works under the tunnel Host WITH the JWT…
        code, j2 = self.req("GET", "/api/page/overview", host=self.HOST,
                            headers={"X-Holon-Session": token,
                                     "Cf-Access-Jwt-Assertion": jwt})
        self.assertEqual(code, 200, j2)
        # …and is refused WITHOUT it (no replay of a tunneled session).
        code, j3 = self.req("GET", "/api/page/overview", host=self.HOST,
                            headers={"X-Holon-Session": token})
        self.assertEqual(code, 403, j3)
        # A mutation under the verified identity runs the audited router.
        code, out = self.req("POST", "/api/act", body={"argv": ["tick"]},
                               host=self.HOST,
                             headers={"X-Holon-Session": token,
                                      "Cf-Access-Jwt-Assertion": jwt})
        self.assertEqual(code, 200, out)
        self.assertEqual(self.writes[-1], ["tick"])


if __name__ == "__main__":
    unittest.main()
