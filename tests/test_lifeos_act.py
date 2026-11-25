"""The five acts, as commands: the judgement stays the operator's, the typing does not.

The Life-OS is short of five filled relations, and each is the operator's call -- but each
currently costs a trip into the Notion UI, which is why they have stayed empty for weeks.

The guards are about the ways a write tool loses or corrupts data:

  * writing when it should not (the dry run),
  * resolving a title to the FIRST match rather than the only one,
  * a direction typo, which is a FALSE attestation rather than a missing one,
  * an empty charter, which anchors nothing while looking done,
  * a malformed date reaching the API.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import lifeos_act as la  # noqa: E402


def page(pid, title, type_name=None, status=None):
    props = {"Name": {"type": "title", "title": [{"plain_text": title}]}}
    if type_name:
        props["Type"] = {"type": "select", "select": {"name": type_name}}
    if status:
        props["Status"] = {"type": "status", "status": {"name": status}}
    return {"id": pid, "properties": props}


class Args:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class ADocumentIsResolvedExactly(unittest.TestCase):
    def test_a_title_that_matches_one_row_resolves(self):
        rows = [page("p1", "Health"), page("p2", "Wealth")]
        self.assertEqual(la.resolve(rows, "Health")["id"], "p1")

    def test_a_title_that_matches_nothing_is_refused(self):
        with self.assertRaises(la.ActError):
            la.resolve([page("p1", "Health")], "Wealth")

    def test_a_title_that_matches_two_rows_is_refused(self):
        """The first match is how the wrong row gets written."""
        rows = [page("p1", "Health"), page("p2", "Health")]
        with self.assertRaises(la.ActError):
            la.resolve(rows, "Health")


class FocusIsAPick(unittest.TestCase):
    def test_the_goals_are_written_as_a_relation(self):
        rows = [page("q1", "Q4 2026", "Quarter"), page("g1", "Goal A", "Goal"),
                page("g2", "Goal B", "Goal")]
        pid, props = la.act_focus({"cadence": rows, "trajectory": rows}, Args(quarter="Q4 2026", titles=["Goal A", "Goal B"]))
        self.assertEqual(pid, "q1")
        self.assertEqual([r["id"] for r in props["Planned Work"]["relation"]], ["g1", "g2"])

    def test_the_goals_are_read_from_the_trajectory_not_the_cadence(self):
        """The first draft resolved both from the one store it had queried, so every goal read as
        missing -- a refusal that looked like a wrong title rather than a wrong store."""
        cadence = [page("q1", "Q4 2026", "Quarter")]
        traj = [page("g1", "Goal A", "Goal")]
        pid, props = la.act_focus({"cadence": cadence, "trajectory": traj},
                                  Args(quarter="Q4 2026", titles=["Goal A"]))
        self.assertEqual([r["id"] for r in props["Planned Work"]["relation"]], ["g1"])

    def test_a_goal_that_does_not_exist_refuses_the_whole_act(self):
        rows = [page("q1", "Q4 2026", "Quarter"), page("g1", "Goal A", "Goal")]
        with self.assertRaises(la.ActError):
            la.act_focus({"cadence": rows, "trajectory": rows}, Args(quarter="Q4 2026", titles=["Goal A", "Nope"]))


class ADirectionIsConstrained(unittest.TestCase):
    def test_a_direction_outside_the_model_is_refused(self):
        rows = [page("s1", "syn-2026-W44-mind")]
        with self.assertRaises(la.ActError):
            la.act_attest({"synthesis": rows}, Args(key="syn-2026-W44-mind", direction="rising"))

    def test_a_real_direction_is_written(self):
        rows = [{"id": "s1", "properties": {
            "Name": {"type": "title", "title": [{"plain_text": "2026-W44 · mind"}]},
            "Key": {"type": "rich_text", "rich_text": [{"plain_text": "syn-2026-W44-mind"}]}}}]
        pid, props = la.act_attest({"synthesis": rows}, Args(key="syn-2026-W44-mind", direction="invest"))
        self.assertEqual(props["Direction"]["select"]["name"], "invest")


class TheDirectionsAreTheWorkspacesOwn(unittest.TestCase):
    """MEASURED 2026-11-25: Synthesis.Direction is select['invest','maintain','drain','unclear'].
    The first draft used the canonical model's prose (rising/steady/falling/mixed) and would have
    been refused every time -- or created four options nobody reads. The workspace is the contract."""

    def test_the_directions_are_the_live_options(self):
        self.assertEqual(la.DIRECTIONS, ("invest", "maintain", "drain", "unclear"))

    def test_a_model_word_that_is_not_an_option_is_refused(self):
        with self.assertRaises(la.ActError):
            la.act_attest({"synthesis": [page("s1", "syn-2026-W44-mind")]},
                          Args(key="syn-2026-W44-mind", direction="rising"))


class AKeyResolvesTheReading(unittest.TestCase):
    """The report prints Keys; the operator types the Key. A reading's TITLE is a human label
    ("2026-W44 · mind"), so resolving by title refused every reading and named the right row missing."""

    def test_a_key_resolves_where_the_title_would_not(self):
        rows = [{"id": "s1", "properties": {
            "Name": {"type": "title", "title": [{"plain_text": "2026-W44 · mind"}]},
            "Key": {"type": "rich_text", "rich_text": [{"plain_text": "syn-2026-W44-mind"}]}}}]
        pid, _ = la.act_attest({"synthesis": rows}, Args(key="syn-2026-W44-mind", direction="invest"))
        self.assertEqual(pid, "s1")

    def test_an_unknown_key_is_refused(self):
        with self.assertRaises(la.ActError):
            la.resolve_key([{"id": "s1", "properties": {}}], "syn-nope")


class ACharterIsNotEmpty(unittest.TestCase):
    def test_an_empty_charter_is_refused(self):
        with self.assertRaises(la.ActError):
            la.act_charter({"areas": [page("a1", "Health")]}, Args(area="Health", charter="   "))

    def test_a_charter_does_not_commit_the_area(self):
        """An agent never moves a row to Active -- the Draft → Active transition is the operator's."""
        stores = {"areas": [page("a1", "Health")],
                  "trajectory": [{"id": "g1", "properties": {
                      "Name": {"type": "title", "title": [{"plain_text": "A body that works"}]},
                      "Key": {"type": "rich_text", "rich_text": [{"plain_text": "traj-body"}]}}}]}
        pid, props = la.act_charter(stores, Args(area="Health", charter="traj-body"))
        self.assertNotIn("Status", props, "the Charter is written; the commitment is not")
        self.assertEqual(props["Charter"]["relation"], [{"id": "g1"}])

    def test_a_charter_is_a_relation_not_rich_text(self):
        """MEASURED: Areas.Charter is a relation to a Trajectory Goal, dual with Trajectory.Chartered."""
        stores = {"areas": [page("a1", "Health")],
                  "trajectory": [{"id": "g1", "properties": {
                      "Name": {"type": "title", "title": [{"plain_text": "G"}]},
                      "Key": {"type": "rich_text", "rich_text": [{"plain_text": "traj-g"}]}}}]}
        _, props = la.act_charter(stores, Args(area="Health", charter="traj-g"))
        self.assertNotIn("rich_text", props["Charter"])


class AValueIsChecked(unittest.TestCase):
    def test_nothing_to_set_is_refused(self):
        with self.assertRaises(la.ActError):
            la.act_value({"atlas": [page("p1", "Someone")]}, Args(person="Someone", reconnect=None,
                                                       touch=None, strategic=None))

    def test_a_malformed_date_never_reaches_the_api(self):
        with self.assertRaises(ValueError):
            la.act_value({"atlas": [page("p1", "Someone")]},
                         Args(person="Someone", reconnect="2026-13-45", touch=None, strategic=None))

    def test_a_touch_cadence_outside_the_live_options_is_refused(self):
        """Atlas.Touch Every is select['Weekly','Fortnightly','Monthly','Quarterly','Never'].
        'Quarter' is not an option; writing it would create one nobody reads."""
        with self.assertRaises(la.ActError):
            la.act_value({"atlas": [page("p1", "Someone")]},
                         Args(person="Someone", reconnect=None, touch="Quarter", strategic=None))

    def test_the_three_fields_are_written(self):
        pid, props = la.act_value({"atlas": [page("p1", "Someone")]},
                                  Args(person="Someone", reconnect="2026-12-01",
                                       touch="Quarterly", strategic="Core"))
        self.assertEqual(props["Reconnect By"]["date"]["start"], "2026-12-01")
        self.assertEqual(props["Touch Every"]["select"]["name"], "Quarterly")


class TheWorkspaceIsPaced(unittest.TestCase):
    """The skill: the bundled client paces itself and backs off on 429, because a naive write path
    loses rows halfway. A guard that only checks the source text would pass with the retry removed."""

    def test_a_429_is_retried_not_raised(self):
        import urllib.error
        calls = {"n": 0}
        real = la.urllib.request.urlopen

        class Resp:
            def __init__(self, payload): self.payload = payload
            def read(self): return self.payload
            def __enter__(self): return self
            def __exit__(self, *a): return False

        def fake(req, timeout=None):
            calls["n"] += 1
            if calls["n"] < 3:
                raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests",
                                             {"Retry-After": "0"}, None)
            return Resp(json.dumps({"ok": True}).encode())

        la.urllib.request.urlopen = fake
        self.addCleanup(lambda: setattr(la.urllib.request, "urlopen", real))
        out = la.Notion("t")._call("GET", "/v1/x")
        self.assertEqual(out, {"ok": True})
        self.assertEqual(calls["n"], 3, "the 429 must be retried, not raised")

    def test_a_400_is_not_retried(self):
        import urllib.error
        calls = {"n": 0}
        real = la.urllib.request.urlopen

        def fake(req, timeout=None):
            calls["n"] += 1
            raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, None)

        la.urllib.request.urlopen = fake
        self.addCleanup(lambda: setattr(la.urllib.request, "urlopen", real))
        with self.assertRaises(la.ActError):
            la.Notion("t")._call("GET", "/v1/x")
        self.assertEqual(calls["n"], 1, "a 400 is the caller's bug; retrying it is noise")


class TheDefaultWritesNothing(unittest.TestCase):
    def test_a_missing_config_is_refused_before_anything_is_built(self):
        """The first draft asserted the dry run here, but a missing config fails first -- so the
        test measured the refusal and called it a dry run."""
        import io, contextlib
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = la.main(["--config", "/nonexistent.json", "charter", "Health", "x"])
        self.assertEqual(rc, 2)
        self.assertIn("/nonexistent.json", err.getvalue())

    def test_no_subcommand_is_refused(self):
        import io, contextlib
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit):
                la.main(["--config", "/nonexistent.json"])

    def test_the_module_has_no_delete_path(self):
        src = (ROOT / "scripts" / "lifeos_act.py").read_text(encoding="utf-8")
        self.assertNotIn("DELETE", src)


if __name__ == "__main__":
    unittest.main()