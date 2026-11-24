"""Every AD answers its own contract (register H23's F3; W5.2).

`docs/decisions/README.md`: a record holds "a law an agent can apply without asking". AD-001..AD-005
each carry `binding:` (the `[checks.class]` entry the heartbeat runs), `subject:`, `waiver:` and
`falsifier:`; AD-006 carries none of them -- a ratified direction change with no mechanism, in a
corpus where the others are all mechanisms.

`pack_ad` is the gate. It accepts two honest states and refuses a third:

  * **bound** -- a `binding:` naming a `[checks.class]` entry, with a `falsifier:` to test it.
  * **meta-invariant** -- explicitly marked, its falsifier another check already runs (AD-005 names
    `guards.empty`).
  * **neither** -- the defect, and what AD-006 is today.

THE PACK NEEDS ITS OWN GUARD BECAUSE IT IS THE KIND THAT CANNOT FAIL LOUDLY. A pack that raises is
invisible if anything above it catches; measured 2026-11-19: `pack_ad` referenced `os.environ`
without importing `os`, so it died with NameError and the AD corpus read clean. The first assertion
here calls it directly, so a dead pack is a red test rather than a silent pass.
"""

import os
import unittest
from pathlib import Path
from unittest import mock

from holon.integrity import lint


def _ad(body: str, *, ident: str = "AD-900") -> str:
    return f"---\nid: {ident}\nstatus: active\ntitle: a test record\n{body}---\n\n# {ident}: a test record\n"


class ThePackRunsAtAll(unittest.TestCase):
    def test_pack_ad_is_callable_and_sees_the_live_corpus(self):
        """The regression: the function existed, was registered, and could not run."""
        from holon.integrity.lint import Findings

        f = Findings()
        lint.pack_ad(None, f)          # raises NameError if `os` is not imported
        self.assertIsInstance(list(f), list)


class ThePackJudgesFrontmatter(unittest.TestCase):
    def setUp(self):
        import tempfile

        # `pack_ad` reads `_REPO / "docs" / "decisions"`, so the fixture is a repo ROOT with that
        # path -- pointing _REPO at the leaf directory finds nothing and every case passes vacuously.
        self.root = Path(tempfile.mkdtemp(prefix="holon-ad-fixture-"))
        self.dir = self.root / "docs" / "decisions"
        self.dir.mkdir(parents=True)
        # The pack checks a binding against the [checks.class] names the LIVE instance declares, so
        # the fixture writes its own holon.toml and points HOLON_HOME at it. Without this the answer
        # depends on whatever instance the developer's shell happens to have, and the same test
        # passes or fails depending on who runs it.
        (self.root / "holon.toml").write_text(
            "[checks.class.some-class]\nname = \"Some class\"\n")
        self._home = mock.patch.dict(os.environ, {"HOLON_HOME": str(self.root)})
        self._home.start()
        self._repo = mock.patch.object(lint, "_REPO", self.root)
        self._repo.start()

    def tearDown(self):
        self._repo.stop()
        self._home.stop()
        import shutil

        shutil.rmtree(self.root, ignore_errors=True)

    def _write(self, name: str, body: str) -> Path:
        p = self.dir / f"{name}.md"
        p.write_text(_ad(body, ident=name))
        return p

    def _rules(self) -> list[tuple[str, str]]:
        from holon.integrity.lint import Findings

        f = Findings()
        lint.pack_ad(None, f)
        return [(r["severity"], r["rule"]) for r in f]

    def test_a_bound_record_is_silent(self):
        self._write("AD-901", 'binding: "some-class"\nfalsifier: "the class stops firing"\n')
        self.assertEqual(self._rules(), [], "a record with a binding and a falsifier is complete")

    def test_a_record_with_neither_is_an_error(self):
        self._write("AD-902", "")
        self.assertIn(("error", "ad.bound"), self._rules(),
                      "an AD nothing executes is the defect the pack exists for")

    def test_a_binding_without_a_falsifier_warns(self):
        self._write("AD-903", 'binding: "some-class"\n')
        self.assertIn(("warning", "ad.falsifier"), self._rules())

    def test_a_meta_invariant_without_a_falsifier_warns(self):
        self._write("AD-904", "meta-invariant: true\n")
        self.assertIn(("warning", "ad.falsifier"), self._rules(),
                      "a record that says it is the rule still owes a way to tell it has lapsed")

    def test_an_explicit_meta_invariant_with_a_falsifier_is_silent(self):
        self._write("AD-905", 'meta-invariant: true\nfalsifier: "another check covers it"\n')
        self.assertEqual(self._rules(), [], "AD-005's shape is honest and must pass")

    def test_an_uppercase_frontmatter_key_still_resolves(self):
        """AD-006 is `ID`/`Title`/`Status` where the corpus is `id`/`status`/`title`. A pack that
        read only one spelling would silently skip the record it exists to catch."""
        p = self.dir / "AD-906.md"
        p.write_text("---\nID: AD-906\nTitle: x\nStatus: Active\n---\n\n# AD-906\n")
        self.assertIn(("error", "ad.bound"), self._rules(),
                      "a key rename must not make a record invisible to the pack")

    def test_a_binding_may_name_a_test_file(self):
        """A record whose guard is a TEST is bound, not silent.

        The pack used to test membership in the instance's [checks.class] names alone, so an AD
        naming its test as a guard warned here while `doctor`'s `ad.unbound` called the same record
        an error -- two readers disagreeing about one field. AD-007 names `tests/test_topics.py`,
        which holds eleven cases asserting exactly its rule.
        """
        (self.root / "tests").mkdir(exist_ok=True)
        (self.root / "tests" / "test_topics.py").write_text("def test_x(): pass\n")
        self._write("AD-908", 'binding: "tests/test_topics.py"\nfalsifier: "x"\n')
        rules = self._rules()
        self.assertNotIn(("warning", "ad.binding"), rules,
                         "a binding that names a real test file resolves")

    def test_a_binding_naming_nothing_is_still_a_warning(self):
        """The other half: the loosening must not make every string resolve."""
        self._write("AD-909", 'binding: "some-future-check"\nfalsifier: "x"\n')
        self.assertIn(("warning", "ad.binding"), self._rules(),
                      "a binding that names neither a class nor a test is a promise")

    def test_the_shared_resolver_agrees_with_itself(self):
        """One rule, two readers -- so test the rule directly, not each caller."""
        cases = {
            "some-class": True,             # declared in the fixture's holon.toml
            "tests/test_topics.py": False,  # no such file in the fixture
            "some-future-check": False,
            "": False,
        }
        (self.root / "tests").mkdir(exist_ok=True)
        (self.root / "tests" / "test_topics.py").write_text("")
        cases["tests/test_topics.py"] = True
        for binding, want in cases.items():
            self.assertEqual(want, lint.binding_resolves(binding, {"some-class": {}}),
                             f"binding_resolves({binding!r})")

    def test_a_declared_binding_is_checked_against_the_live_instance(self):
        self._write("AD-907", 'binding: "not-a-real-class"\nfalsifier: "x"\n')
        rules = self._rules()
        self.assertIn(("warning", "ad.binding"), rules,
                      "a binding naming a class nobody runs is a binding nobody checks")


class TheLiveCorpus(unittest.TestCase):
    """The pack's verdict on the corpus this repository actually ships."""

    def test_every_record_in_the_live_corpus_is_bound(self):
        """AD-006 WAS the one record the pack refused, and it no longer is.

        This test used to assert the opposite -- that `ad.bound` fired on AD-006 -- and its own
        message said what to do when that stopped being true: "AD-006 was resolved and this test
        should name the fix." It was resolved: AD-006 carries `Binding: "four-axes-current"` and a
        `Falsifier:` in its frontmatter, and the instance registers the check
        (`[checks.class.four-axes-current]`), so the binding names something the heartbeat runs.

        The property worth guarding is the whole corpus, not one record: an AD nothing executes
        decays into prose. So this asserts no record is unbound, and the moment one is, the pack
        names it.
        """
        from holon.integrity.lint import Findings

        f = Findings()
        lint.pack_ad(None, f)
        unbound = [r["where"] for r in f if r["rule"] == "ad.bound"]
        self.assertEqual([], unbound,
                         "a decision record carries neither a binding nor a meta-invariant "
                         f"marker, so nothing executes it: {unbound}")
        self.assertEqual([], [r["where"] for r in f if r["rule"] == "ad.falsifier"],
                         "a bound record names no falsifier, so its binding cannot be tested")