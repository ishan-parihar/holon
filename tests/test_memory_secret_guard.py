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


if __name__ == "__main__":
    unittest.main()
