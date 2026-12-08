"""`[memory] secret_guard` (Q6): the write door's posture toward credential shapes.

The default `scrub` is the HOLON-MEM v2 G2 contract — redact to `[REDACTED:<kind>]`, never drop,
because "a secret was mishandled here" is itself worth keeping (tests/test_memory_scrub.py).
`reject` is the stricter door for an instance that would rather an agent learn the pointer than
have the secret neutralised after the fact: the write is refused and the error names the
indirection to store instead — an environment variable's NAME, resolved by
`[secrets.dept.<slug>]` — and a value that is itself a reference (`$VAR`, `name://…`) is not a
credential shape.

Every secret below is ASSEMBLED at runtime, for the reason test_memory_scrub.py records: an
editor that redacts credential-shaped literals on the way to disk would hand these tests a
redacted "secret" and make them pass vacuously.
"""
import unittest

from tests.helpers import KernelCase


class TheDefaultStaysScrub(KernelCase):

    def test_the_kernel_wires_the_default_guard(self):
        self.assertEqual(self.k.memory.secret_guard, "scrub")

    def test_a_secret_is_still_redacted_not_refused(self):
        secret = "sk-" + "live" + "0123456789abcdef" * 2
        it = self.k.memory.add_item("org", "lesson",
                                    f"the deploy failed because the key {secret} was wrong",
                                    "guard:1")
        stored = self.k.mconn.execute("SELECT content FROM items WHERE id=?",
                                      (it["id"],)).fetchone()[0]
        self.assertIn("[REDACTED:", stored)
        self.assertNotIn(secret, stored)


class RejectGuard(KernelCase):
    config = '[memory]\nsecret_guard = "reject"\n'

    def test_the_config_reaches_the_memory_door(self):
        self.assertEqual(self.k.memory.secret_guard, "reject")

    def test_a_credential_shaped_write_is_refused_with_a_remediation(self):
        secret = "sk-" + "live" + "0123456789abcdef" * 2
        with self.assertRaises(ValueError) as ctx:
            self.k.memory.add_item("org", "lesson",
                                   f"the deploy key is {secret}", "guard:2")
        msg = str(ctx.exception)
        self.assertIn("environment variable", msg,
                      "the refusal names the indirection to store instead")
        self.assertIn("[secrets.dept.", msg)
        leaked = self.k.mconn.execute(
            "SELECT count(*) FROM items WHERE content LIKE ?", (f"%{secret}%",)).fetchone()[0]
        self.assertEqual(leaked, 0, "and nothing credential-shaped reached the store")

    def test_an_assigned_secret_is_refused_too(self):
        secret = "cfg-" + "9f8e7d6c5b4a3210"
        with self.assertRaises(ValueError):
            self.k.memory.add_item("org", "fact", f"the api_key = {secret} lives on the box",
                                   "guard:3")

    def test_an_indirection_is_not_a_secret(self):
        it = self.k.memory.add_item(
            "org", "lesson",
            "deploys read the key from $PROD_DEPLOY_KEY; token = $PROD_DEPLOY_TOKEN by name",
            "guard:4")
        self.assertEqual(it["action"], "created",
                         "a pointer is exactly what the guard exists to teach")

    def test_ordinary_content_is_untouched(self):
        it = self.k.memory.add_item("org", "fact", "the deploy runs at 07:00 UTC", "guard:5")
        self.assertEqual(it["action"], "created")


class TheGuardIsOneDefinition(KernelCase):

    def test_the_doctor_audit_reads_the_same_shapes(self):
        """`secret_violation` is the predicate the write guard and `memory.plaintext_secret`
        share, so the door and the check cannot disagree about what a secret is."""
        from holon.capabilities.memory import secret_violation
        from holon.integrity.metrics import plaintext_secrets
        secret = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
        self.k.memory.secret_guard = "scrub"  # let it in, then ask the audit
        self.k.memory.add_item("org", "fact", f"token {secret}", "guard:6")
        # the scrub already redacted it, so the audit must NOT flag the stored row
        self.assertEqual(plaintext_secrets(self.k.mconn), [])
        # and the predicate itself sees the raw shape
        self.assertIsNotNone(secret_violation(f"token {secret}"))

    def test_a_scrubbed_row_does_not_re_violate(self):
        """`assigned_secret` scrub output is `name = [REDACTED:secret]` -- the placeholder
        itself must not satisfy the pattern, or every scrubbed row fails the audit forever."""
        from holon.capabilities.memory import scrub_text, secret_violation
        secret = "cfg-" + "9f8e7d6c5b4a3210"
        scrubbed = scrub_text(f"the api_key = {secret} lives on the box")
        self.assertIn("[REDACTED:secret]", scrubbed)
        self.assertIsNone(secret_violation(scrubbed),
                          "scrub output is clean: the audit shares this predicate")


class FilenameProseIsNotASecret(KernelCase):
    """`secret: memory.db` is a sentence ABOUT a file, not an assignment of a credential.

    The live false positive (itm_01M7NGYC2Z3ZN1VSJQCFDD519X) read "a file doctor classifies
    as a secret: memory.db sits in ..." -- `assigned_secret` matched `secret:` + a 9-char
    value that was a bare filename. A value that ends in a short alphabetic extension IS a
    filename or a path; a real credential does not look like `name.ext`.
    """

    def test_a_bare_filename_after_a_keyword_is_not_a_violation(self):
        from holon.capabilities.memory import secret_violation
        prose = ("a file doctor classifies as a secret: memory.db sits in the "
                 "instance root and the check flags it")
        self.assertIsNone(secret_violation(prose))

    def test_path_shaped_values_are_not_violations_either(self):
        from holon.capabilities.memory import secret_violation
        self.assertIsNone(secret_violation("token file: config/secrets.yaml is gitignored"))
        self.assertIsNone(secret_violation("the password: vault.kdbx export lives offline"))

    def test_real_assigned_secrets_still_violate(self):
        from holon.capabilities.memory import secret_violation
        secret = "cfg-" + "9f8e7d6c5b4a3210"
        self.assertEqual(secret_violation(f"the api_key = {secret} lives on the box"),
                         "assigned_secret")
        self.assertEqual(secret_violation("password: hunter2"), "assigned_secret")
        # a dotted value whose tail is not a short alphabetic extension still counts
        self.assertIsNotNone(secret_violation("secret: a1b2c3d4e5f6a7b8.c9d8e7f6a5b4"))

    def test_filename_prose_passes_the_reject_door(self):
        it = self.k.memory.add_item(
            "org", "fact",
            "a file doctor classifies as a secret: memory.db sits in the instance root",
            "guard:7")
        self.assertEqual(it["action"], "created")


class SupersededRowsDoNotFlagForever(KernelCase):
    """`memory.plaintext_secret` audits what the organization still BELIEVES. A row whose
    content was replaced by a superseding item is history -- the live belief is the
    successor's text, and a pre-scrub wording buried in a superseded row must not hold
    the check red forever with no verb able to reach it."""

    def test_a_superseded_row_is_not_scanned(self):
        from holon.integrity.metrics import plaintext_secrets
        secret = "AKIA" + "IOSFODNN7EXAMPLE"
        it = self.k.memory.add_item("org", "fact", "an ordinary fact", "guard:8")
        self.k.mconn.execute("UPDATE items SET content=? WHERE id=?", (f"key {secret}", it["id"]))
        self.assertEqual(len(plaintext_secrets(self.k.mconn)), 1)
        self.k.mconn.execute("UPDATE items SET superseded_by='itm_successor' WHERE id=?",
                             (it["id"],))
        self.assertEqual(plaintext_secrets(self.k.mconn), [])

    def test_a_live_row_still_flags(self):
        from holon.integrity.metrics import plaintext_secrets
        secret = "AKIA" + "IOSFODNN7EXAMPLE"
        it = self.k.memory.add_item("org", "fact", "an ordinary fact", "guard:9")
        self.k.mconn.execute("UPDATE items SET content=? WHERE id=?", (f"key {secret}", it["id"]))
        self.assertEqual(len(plaintext_secrets(self.k.mconn)), 1)


class RewordIsTheCleanPath(KernelCase):
    """`memory reword` rewrites an item's content through the same door every write uses:
    the reject guard refuses a credential shape, the scrub redacts one under `scrub`, and
    the change lands in the version trail so `memory revert` can undo it."""

    def test_reword_replaces_content_and_records_a_version(self):
        it = self.k.memory.add_item("org", "fact", "the deploy runs at 07:00 UTC", "guard:10")
        out = self.k.memory.reword(it["id"], "the deploy runs at 06:30 UTC",
                                   actor="test", rationale="clock moved")
        self.assertEqual(out["content"], "the deploy runs at 06:30 UTC")
        hist = self.k.memory.history(it["id"])
        self.assertEqual(hist[-1]["operation"], "reword")
        self.assertEqual(hist[-1]["actor"], "test")

    def test_reword_goes_through_the_scrub(self):
        secret = "sk-" + "live" + "0123456789abcdef" * 2
        it = self.k.memory.add_item("org", "fact", "an ordinary fact", "guard:11")
        out = self.k.memory.reword(it["id"], f"the key {secret} rotated")
        self.assertNotIn(secret, out["content"])
        self.assertIn("[REDACTED:", out["content"])

    def test_reword_clears_a_violation_the_audit_flags(self):
        from holon.integrity.metrics import plaintext_secrets
        it = self.k.memory.add_item("org", "fact", "an ordinary fact", "guard:12")
        secret = "AKIA" + "IOSFODNN7EXAMPLE"
        self.k.mconn.execute("UPDATE items SET content=? WHERE id=?", (f"key {secret}", it["id"]))
        self.assertEqual(len(plaintext_secrets(self.k.mconn)), 1)
        # a reword carrying the same shape is itself refused under reject; under scrub it is
        # redacted, which is enough to clear the audit either way
        self.k.memory.reword(it["id"], "the deploy key rotated; store the NAME, not the value")
        self.assertEqual(plaintext_secrets(self.k.mconn), [])


class RewordUnderReject(KernelCase):
    config = '[memory]\nsecret_guard = "reject"\n'

    def test_a_credential_shaped_reword_is_refused(self):
        secret = "sk-" + "live" + "0123456789abcdef" * 2
        it = self.k.memory.add_item("org", "fact", "an ordinary fact", "guard:13")
        with self.assertRaises(ValueError):
            self.k.memory.reword(it["id"], f"the key is {secret}")
        self.assertEqual(self.k.memory.get_item(it["id"])["content"], "an ordinary fact")

    def test_a_clean_reword_is_accepted(self):
        it = self.k.memory.add_item("org", "fact", "an ordinary fact", "guard:14")
        out = self.k.memory.reword(it["id"], "the deploy key is stored as $PROD_DEPLOY_KEY")
        self.assertIn("$PROD_DEPLOY_KEY", out["content"])


if __name__ == "__main__":
    unittest.main()
