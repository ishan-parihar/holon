"""C.2: the pure-stdlib Cloudflare R2 backup — SigV4 signing, the encryption
fail-closed gate, the 8 GiB free-tier cap with 7-daily/4-weekly pruning, and a
dry-run that touches the network for reads only (zero uploads).

The S3 side is a local stdlib HTTP fake: it records every request and answers
PUT/GET/DELETE/LIST, so the tests prove the wire format (Authorization header,
path-style keys) without any third-party dependency — exactly the constraint the
module lives under.
"""
import os
import tarfile
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from tests.helpers import KernelCase

from holon.integrity import backup_r2

NS = "http://s3.amazonaws.com/doc/2006-03-01/"


class FakeS3(BaseHTTPRequestHandler):
    """Path-style fake: /<bucket>/<key...>, plus /<bucket>?list-type=2."""

    store: dict = {}
    requests: list = []

    def log_message(self, *a):  # quiet
        pass

    def _parts(self):
        u = urllib.parse.urlparse(self.path)
        seg = [s for s in u.path.split("/") if s]
        bucket = seg[0] if seg else ""
        key = "/".join(seg[1:])
        query = urllib.parse.parse_qs(u.query)
        return bucket, key, query

    def _send(self, code, body=b"", ctype="application/octet-stream"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_PUT(self):
        bucket, key, _ = self._parts()
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n)
        FakeS3.requests.append(("PUT", key, self.headers.get("Authorization")))
        FakeS3.store[key] = body
        self._send(200)

    def do_GET(self):
        bucket, key, query = self._parts()
        FakeS3.requests.append(("GET", key or "?list", self.headers.get("Authorization")))
        if "list-type" in query:
            prefix = (query.get("prefix") or [""])[0]
            items = [(k, v) for k, v in sorted(FakeS3.store.items())
                     if k.startswith(prefix)]
            contents = "".join(
                f"<Contents><Key>{k}</Key><Size>{len(v)}</Size>"
                f"<LastModified>2026-12-21T00:00:00.000Z</LastModified></Contents>"
                for k, v in items)
            xml = (f'<?xml version="1.0" encoding="UTF-8"?>'
                   f'<ListBucketResult xmlns="{NS}"><Name>{bucket}</Name>'
                   f"{contents}<IsTruncated>false</IsTruncated></ListBucketResult>")
            self._send(200, xml.encode(), "application/xml")
        elif key in FakeS3.store:
            self._send(200, FakeS3.store[key])
        else:
            self._send(404, b"NoSuchKey")

    def do_DELETE(self):
        bucket, key, _ = self._parts()
        FakeS3.requests.append(("DELETE", key, self.headers.get("Authorization")))
        FakeS3.store.pop(key, None)
        self._send(204)


class FakeS3Server:
    def __init__(self):
        FakeS3.store = {}
        FakeS3.requests = []
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), FakeS3)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def cfg(self) -> dict:
        return {"account_id": "testacct", "access_key_id": "AKIDEXAMPLE",
                "secret_access_key": "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY",
                "bucket": "holon-test", "endpoint": f"http://127.0.0.1:{self.port}",
                "secrets_recipient": ""}

    def client(self) -> backup_r2.R2Client:
        return backup_r2.R2Client(self.cfg())

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def _fake_encrypt(src: Path, dst_base: Path, recipient: str) -> Path:
    """Stand-in for age/gpg in tests: a deterministic 'encrypted' artifact."""
    out = Path(str(dst_base) + ".age")
    out.write_bytes(b"FAKEAGE1" + src.read_bytes()[::-1])
    return out


class SigV4AndClient(unittest.TestCase):
    def setUp(self):
        self.srv = FakeS3Server()
        self.addCleanup(self.srv.stop)

    def test_put_get_delete_roundtrip(self):
        c = self.srv.client()
        c.put("daily/dbs-20261221T000000Z.tar.gz", b"payload-bytes")
        self.assertEqual(c.get("daily/dbs-20261221T000000Z.tar.gz"), b"payload-bytes")
        c.delete("daily/dbs-20261221T000000Z.tar.gz")
        self.assertEqual(FakeS3.store, {})

    def test_sigv4_authorization_header_on_wire(self):
        c = self.srv.client()
        c.put("weekly/manifest-20261221T000000Z.json", b"{}")
        methods = {m: a for m, k, a in FakeS3.requests if m == "PUT"}
        auth = FakeS3.requests[-1][2]
        self.assertTrue(auth.startswith("AWS4-HMAC-SHA256 "))
        self.assertIn("Credential=AKIDEXAMPLE/", auth)
        self.assertIn("/auto/s3/aws4_request", auth)
        self.assertIn("SignedHeaders=", auth)
        self.assertIn("Signature=", auth)
        self.assertIn("x-amz-content-sha256", auth)

    def test_list_returns_key_size(self):
        c = self.srv.client()
        c.put("daily/a-20261221T000000Z.tar.gz", b"x" * 100)
        c.put("weekly/b-20261221T000000Z.json", b"{}")
        objs = c.list()
        self.assertEqual({o["key"] for o in objs},
                         {"daily/a-20261221T000000Z.tar.gz",
                          "weekly/b-20261221T000000Z.json"})
        self.assertEqual(objs[0]["size"], 100)

    def test_status(self):
        c = self.srv.client()
        c.put("daily/x-20261221T000000Z.tar.gz", b"y" * 50)
        st = backup_r2.r2_status(self.srv.cfg(), client=c)
        self.assertEqual(st["objects"], 1)
        self.assertEqual(st["bytes"], 50)
        self.assertEqual(st["by_tier"]["daily"]["objects"], 1)


class PrunePlan(unittest.TestCase):
    def _objs(self, tier, n, size):
        return [{"key": f"{tier}/dbs-202601{d:02d}T000000Z.tar.gz", "size": size,
                 "last_modified": ""} for d in range(1, n + 1)]

    def test_fits_without_pruning(self):
        objs = self._objs("daily", 3, 10)
        plan = backup_r2.plan_prune(objs, 5, cap=100)
        self.assertTrue(plan["fits"])
        self.assertEqual(plan["delete"], [])

    def test_prunes_oldest_daily_beyond_keep(self):
        # 10 daily run-sets of 1 GiB each (1 object per set); new upload 1 GiB;
        # cap 9 GiB forces deleting the 2 oldest run-sets (keep_daily=7).
        objs = self._objs("daily", 10, 1024 ** 3)
        plan = backup_r2.plan_prune(objs, 1024 ** 3, cap=9 * 1024 ** 3,
                                    keep_daily=7, keep_weekly=4)
        self.assertTrue(plan["fits"])
        self.assertEqual(len(plan["delete"]), 2)
        self.assertTrue(all("20260101" in k or "20260102" in k
                            for k in plan["delete"]))
        # the newest 7 daily sets are never touched
        self.assertFalse(any("20260108" in k or "20260109" in k or "20260110" in k
                             for k in plan["delete"]))

    def test_refuses_when_still_over_cap(self):
        objs = self._objs("daily", 3, 5 * 1024 ** 3)   # all within keep_daily=7
        plan = backup_r2.plan_prune(objs, 1024 ** 3, cap=1024 ** 3,
                                    keep_daily=7, keep_weekly=4)
        self.assertFalse(plan["fits"])
        self.assertEqual(plan["delete"], [])

    def test_weekly_pruned_only_after_daily_exhausted(self):
        # daily alone covers the overflow: the 3 oldest daily sets (beyond
        # keep_daily=7) free enough; no weekly object may be touched.
        daily = self._objs("daily", 10, 200)
        weekly = self._objs("weekly", 6, 100)
        objs = daily + weekly
        plan = backup_r2.plan_prune(objs, 400, cap=2500,
                                    keep_daily=7, keep_weekly=4)
        self.assertTrue(plan["fits"])
        tiers_deleted = {k.split("/")[0] for k in plan["delete"]}
        self.assertEqual(tiers_deleted, {"daily"})
        self.assertEqual(len(plan["delete"]), 3)   # the 3 oldest daily run-sets

    def test_weekly_pruned_when_daily_insufficient(self):
        # daily's prunable pool is too small; weekly beyond keep_weekly=4 goes next.
        daily = self._objs("daily", 8, 100)         # only 1 set prunable (keep 7)
        weekly = self._objs("weekly", 6, 400)
        objs = daily + weekly
        plan = backup_r2.plan_prune(objs, 300, cap=3000,
                                    keep_daily=7, keep_weekly=4)
        self.assertTrue(plan["fits"])
        tiers_deleted = {k.split("/")[0] for k in plan["delete"]}
        self.assertEqual(tiers_deleted, {"daily", "weekly"})


class BackupFlow(KernelCase):
    def setUp(self):
        super().setUp()
        self.srv = FakeS3Server()
        self.addCleanup(self.srv.stop)
        self.secrets_home = self.tmp / "empty-config"
        self.secrets_home.mkdir()
        # no real ~/.config/holon is ever read: secrets_home is injected
        self.env = mock.patch.dict(os.environ, {"R2_SECRETS_RECIPIENT": "age1test"})
        self.env.start()
        self.addCleanup(self.env.stop)
        enc = mock.patch.object(backup_r2, "_encrypt_file", _fake_encrypt)
        enc.start()
        self.addCleanup(enc.stop)

    def _run(self, **kw):
        return backup_r2.r2_backup(self.k, client=self.srv.client(),
                                   secrets_home=self.secrets_home, **kw)

    def test_dry_run_uploads_nothing(self):
        out = self._run(dry_run=True)
        self.assertEqual(out["status"], "dry-run")
        self.assertEqual(out["uploaded"], [])
        writes = [r for r in FakeS3.requests if r[0] in ("PUT", "DELETE")]
        self.assertEqual(writes, [])
        kinds = {b["kind"] for b in out["bundles"]}
        self.assertEqual(kinds, {"dbs", "secrets", "manifest"})
        self.assertTrue(all(b["bytes"] > 0 for b in out["bundles"]))

    def test_upload_then_restore_roundtrip(self):
        out = self._run(dry_run=False, tier="daily")
        self.assertEqual(out["status"], "uploaded")
        keys = [k for m, k, a in FakeS3.requests if m == "PUT"]
        self.assertTrue(any(k.startswith("daily/dbs-") and k.endswith(".tar.gz")
                            for k in keys))
        self.assertTrue(any(k.startswith("daily/secrets-") and k.endswith(".age")
                            for k in keys))
        # manifest is uploaded LAST so it never names in-flight objects
        self.assertTrue(keys[-1].startswith("daily/manifest-"))
        # every upload carried a SigV4 Authorization header
        for m, k, a in FakeS3.requests:
            if m == "PUT":
                self.assertTrue(a.startswith("AWS4-HMAC-SHA256 "))
        # restore: manifest + checksums verified, dbs tarball extracts
        dest = self.tmp / "restored"
        r = backup_r2.r2_restore_latest(client=self.srv.client(), dest=dest)
        self.assertTrue((dest / "r2-manifest.json").is_file())
        extracted = [p for p in dest.rglob("*") if p.is_file()]
        self.assertTrue(any(".db" in p.name or "holon.toml" in p.name
                            or "web_auth" in p.name or "chair" in p.name
                            for p in extracted))
        self.assertTrue(r["restored"])

    def test_backup_refuses_unencrypted_secrets(self):
        # No recipient in env AND no _encrypt_file fallback path: build_bundles must
        # raise before a single byte reaches the bucket.
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("R2_SECRETS_RECIPIENT", None)
            os.environ.pop("HOLON_BACKUP_SECRETS_RECIPIENT", None)
            with self.assertRaises(backup_r2.EncryptionRequired):
                self._run(dry_run=True)
        writes = [r for r in FakeS3.requests if r[0] in ("PUT", "DELETE")]
        self.assertEqual(writes, [])

    def test_dbs_tarball_is_gzip_and_members_home_relative(self):
        built = backup_r2.build_bundles(self.k, self.tmp / "b",
                                         secrets_home=self.secrets_home)
        dbs_tgz = next(b["path"] for b in built["bundles"] if b["kind"] == "dbs")
        with open(dbs_tgz, "rb") as f:
            head = f.read(2)
        self.assertEqual(head, b"\x1f\x8b")   # gzip magic
        with tarfile.open(dbs_tgz, "r:gz") as tf:
            names = tf.getnames()
        self.assertTrue(any(n.endswith(".db") or ".db" in n for n in names))
        self.assertFalse(any(".git/" in n for n in names))


class LoadConfig(unittest.TestCase):
    """`load_config` is the fail-closed door every R2 path walks through — the
    BackupFlow tests inject a fake client, so this is the only coverage of the
    env/file -> cfg mapping itself."""

    _VARS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY",
             "R2_BUCKET", "R2_ENDPOINT", "R2_SECRETS_RECIPIENT",
             "HOLON_BACKUP_SECRETS_RECIPIENT")

    def _env(self, **kw):
        env = {k: "" for k in self._VARS}
        env.update(kw)
        return mock.patch.dict(os.environ, env, clear=False)

    def test_unconfigured_fails_closed_naming_the_env_vars(self):
        with self._env():
            for k in self._VARS:
                os.environ.pop(k, None)
            with self.assertRaises(backup_r2.R2Error) as cm:
                backup_r2.load_config()
        msg = str(cm.exception)
        self.assertIn("R2_ACCOUNT_ID", msg)
        self.assertIn("R2_ACCESS_KEY_ID", msg)
        self.assertIn("R2_SECRET_ACCESS_KEY", msg)

    def test_configured_env_maps_to_stripped_keys(self):
        with self._env(R2_ACCOUNT_ID="acct1", R2_ACCESS_KEY_ID="AK",
                       R2_SECRET_ACCESS_KEY="SK", R2_BUCKET="bkt"):
            cfg = backup_r2.load_config()
        self.assertEqual(cfg["account_id"], "acct1")
        self.assertEqual(cfg["access_key_id"], "AK")
        self.assertEqual(cfg["secret_access_key"], "SK")
        self.assertEqual(cfg["bucket"], "bkt")
        self.assertEqual(cfg["endpoint"],
                         "https://acct1.r2.cloudflarestorage.com")


if __name__ == "__main__":
    unittest.main()
