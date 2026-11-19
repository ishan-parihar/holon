"""No secret may reach `memory.db` (HOLON-MEM v2 G2; `2026-11-18-holon-mem-v2-grounded-upgrade-plan.md` §4).

The write path consolidated whatever it was handed. A lesson that quoted an API key, a bearer token or
a connection string stored it verbatim, and `memory search` returned it to whoever asked. The scrub is
deterministic and redacts to `[REDACTED:<kind>]` -- it never drops the item, because the fact that a
secret was mishandled is itself worth keeping.

Every secret below is ASSEMBLED at runtime. An editor that redacts credential-shaped literals on the
way to disk would otherwise hand these tests a redacted "secret" and make them pass vacuously --
measured while writing this file, which is why the pieces are joined here rather than written out.
"""

import unittest

from tests.helpers import KernelCase


class TheScrubOnTheWritePath(KernelCase):
    def _content(self, item_id: str) -> str:
        return self.k.mconn.execute("SELECT content FROM items WHERE id=?", (item_id,)).fetchone()[0]

    def _all_content(self) -> str:
        return "\n".join(r[0] for r in self.k.mconn.execute("SELECT content FROM items"))

    def test_an_api_key_in_a_lesson_is_redacted_not_stored(self):
        secret = "sk-" + "live" + "0123456789abcdef" * 2
        it = self.k.memory.add_item("org", "lesson",
                                    f"the deploy failed because the key {secret} was wrong",
                                    "scrub:1")
        stored = self._content(it["id"])
        self.assertFalse(secret in stored, "the key is in memory.db verbatim")
        self.assertIn("[REDACTED:", stored)
        self.assertFalse(secret in self._all_content(), "and it is nowhere else in the store")

    def test_the_item_survives_the_scrub(self):
        """Redact, never drop: that a secret was mishandled is worth keeping."""
        token = "ghp_" + "abcdefghijklmnopqrstuvwxyz0123456789"
        it = self.k.memory.add_item("org", "decision", f"use token {token}", "scrub:2")
        self.assertEqual(it["action"], "created")
        stored = self._content(it["id"])
        self.assertIn("[REDACTED:", stored)
        self.assertFalse(token in stored)

    def test_a_postgres_url_credential_is_redacted_and_the_url_survives(self):
        password = "hunt" + "er2"
        url = f"postgres://holon:{password}@db.internal:5432/prod"
        it = self.k.memory.add_item("org", "fact", f"the db lives at {url}", "scrub:3")
        stored = self._content(it["id"])
        self.assertFalse(password in stored, "the password is in memory.db verbatim")
        self.assertIn("[REDACTED:password]", stored)
        self.assertIn("postgres://holon:", stored, "the scheme and host survive, so the row still reads")

    def test_an_assigned_secret_is_redacted(self):
        secret = "cfg-" + "9f8e7d6c5b4a3210"
        it = self.k.memory.add_item("org", "fact", f"the api_key = {secret} is in the deploy box",
                                    "scrub:4")
        stored = self._content(it["id"])
        self.assertFalse(secret in stored)
        self.assertIn("[REDACTED:secret]", stored)

    def test_ordinary_content_is_untouched(self):
        it = self.k.memory.add_item("org", "fact", "the deploy runs at 07:00 UTC", "scrub:5")
        self.assertEqual(self._content(it["id"]), "the deploy runs at 07:00 UTC")
