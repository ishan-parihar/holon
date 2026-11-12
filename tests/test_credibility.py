"""The credibility engine's own guards — run offline, against fakes, on every push.

What is pinned here is the part of the engine that could quietly start lying:

- **unmeasured is never zero.** A surface the collectors cannot reach reports
  UNMEASURED with the reason, never 0, because a missing reading that reads as a
  failing one is the one failure a measurement system must not have.
- **the count excludes its own repositories.** The external-PR metric must not credit
  a maintainer's own merge traffic; the query that does the exclusion is asserted here,
  because dropping `-user:` would silently turn the engine's centre of gravity into a
  vanity number.
- **contributors are counted by author identity, not by pull request.** The criterion
  asks how many distinct people trusted the project with a merge.
- **the packet carries its evidence.** Every rendered claim links to the surface it was
  read from, or it does not render.
- **a hand-read number is marked as one.** A manual metric keeps its evidence URL but is
  stamped `(read by hand)` so it never passes itself off as a live API reading.
- **readiness is a floor of four, not a wishlist.** A repository missing a licence or a
  contributing guide cannot have its attention spent on it (law 3).
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "credibility"))

from collectors import GitHubCollector, Reading, Transport, unmeasured  # noqa: E402
from ledger import Goal, Row, measure, reviewer_packet, to_json, gap_report  # noqa: E402
from readiness import WEIGHTS, audit_repo  # noqa: E402

OWNER = "someone"


class FakeTransport:
    """The public surfaces, as tables. No network, no clock, no tokens.

    Two distinctions it must be able to make, because the engine's integrity rests on
    both: a surface that **answers zero** (a real measurement of nothing) and a surface
    that is **unreachable** (no measurement at all). `dead` holds substrings of the
    path/query that should fail to answer, which is the difference the ledger reports.
    """

    def __init__(self, search: dict | None = None, contents: set | None = None,
                 repo: dict | None = None, dead: set | None = None) -> None:
        self.search = search or {}
        self.contents = contents or set()
        self.repo = repo or {"stargazers_count": 7, "topics": ["a", "b", "c"], "description": "x"}
        self.dead = dead or set()

    def _is_dead(self, text: str) -> bool:
        return any(marker in text for marker in self.dead)

    def get_json(self, path: str, params: dict | None = None):
        if path == "/search/issues":
            q = (params or {}).get("q", "")
            if self._is_dead(q):
                return 0, {}
            for key, body in self.search.items():
                if key in q:
                    return 200, body
            return 200, {"total_count": 0, "items": []}
        if "/contents/" in path:
            if self._is_dead(path):
                return 0, {}
            # a path is stored by its repo-relative form; the transport builds the full one
            tail = path.split("/contents/", 1)[1]
            return (200, {"name": tail}) if tail in self.contents else (404, {})
        if path.endswith(f"/repos/{OWNER}/example"):
            return 200, self.repo
        return 404, {}


def _gh(**kw) -> GitHubCollector:
    """Build a collector whose transport is a fake, bypassing Transport's init."""
    gh = GitHubCollector.__new__(GitHubCollector)
    gh.owner = OWNER
    gh.t = FakeTransport(**kw)
    return gh


GOAL = f"""
[goal]
id     = "test-goal"
reward = "the reward"
source = "https://example.test/terms"

[github]
owner    = "{OWNER}"
flagship = "example"

[[criterion]]
id          = "external_prs"
metric      = "github.prs_merged_external_12mo"
threshold   = 100
window_days = 365

[[criterion]]
id          = "manual_metric"
metric      = "github.dependents"
repo        = "example"
threshold   = 500
value       = 612
evidence_url = "https://github.com/{OWNER}/example/network/dependents"

[[criterion]]
id          = "unreachable_metric"
metric      = "github.external_contributors_12mo"
repo        = "example"
threshold   = 20
"""


def load_goal() -> Goal:
    """The goal fixture, written to a temp file so `tomllib` reads it the same way it reads an operator's."""
    import tempfile

    scratch = Path(tempfile.mkdtemp(prefix="cred-goal-"))
    (scratch / "goal.toml").write_text(GOAL.replace("{OWNER}", OWNER), encoding="utf-8")
    return Goal.load(scratch / "goal.toml")


class TestTransport(unittest.TestCase):
    """The `gh` argv is a contract, not a detail: a wrong flag reads as a dead surface.

    The first live run reported every criterion UNMEASURED because `gh api` was called
    without a method. `gh` answers a call that carries fields with POST, `POST
    /search/issues` is a 404, and a 404 is indistinguishable in the ledger from a
    surface the engine cannot reach. Both pins below are what a future refactor would
    otherwise break silently.
    """

    def test_every_read_states_its_method(self):
        t = Transport.__new__(Transport)
        t.gh = "gh"
        argv = t._gh_argv("/search/issues", {"q": "author:x type:pr"})
        self.assertIn("-X", argv)
        self.assertIn("GET", argv)
        self.assertNotIn("POST", argv)

    def test_the_params_still_reach_the_argv(self):
        t = Transport.__new__(Transport)
        t.gh = "gh"
        argv = t._gh_argv("/search/issues", {"q": "author:x type:pr", "per_page": 1})
        self.assertIn("q=author:x type:pr", argv)
        self.assertIn("per_page=1", argv)


class TestScaleResilience(unittest.TestCase):
    """The three facts that decide whether a weekly pass survives at 52 repositories.

    Each of these was measured, not assumed: the script lane runs as an agent user
    whose `gh` has no keyring; unauthenticated search allows ~10 requests a minute;
    and a rate-limited surface must not be re-hit in a loop.
    """

    def test_a_gh_without_a_session_is_not_treated_as_a_credential(self):
        """The agent user's `gh` resolves on PATH and answers nothing. That is not auth."""
        t = Transport.__new__(Transport)
        t.gh = "gh"
        t._gh_bin = "gh"
        t.token = None
        t.cache_dir = None
        t.cache_ttl_s = 3600
        # a `gh` whose auth status fails must be refused as a credential
        with unittest.mock.patch("collectors.subprocess.run") as run:
            run.return_value = subprocess.CompletedProcess(args=[], returncode=1,
                                                           stdout="", stderr="not logged in")
            self.assertFalse(t._gh_authenticated())
            run.return_value = subprocess.CompletedProcess(args=[], returncode=0,
                                                           stdout="logged in", stderr="")
            self.assertTrue(t._gh_authenticated())

    def test_a_response_is_cached_and_the_second_read_never_hits_the_api(self):
        calls = []

        class CountingTransport(Transport):
            def _fetch(self, path, params):
                calls.append(path)
                return 200, {"total_count": 5}

        with tempfile.TemporaryDirectory() as scratch:
            t = CountingTransport(gh_bin=None, cache_dir=scratch)
            first = t.get_json("/search/issues", {"q": "x"})
            second = t.get_json("/search/issues", {"q": "x"})
            self.assertEqual(first, second)
            self.assertEqual(len(calls), 1, "the second read must come from the cache")

    def test_a_rate_limited_surface_serves_a_stale_copy_rather_than_a_guess(self):
        with tempfile.TemporaryDirectory() as scratch:
            t = Transport.__new__(Transport)
            t.gh = None
            t._gh_bin = None
            t.token = None
            t.cache_dir = Path(scratch)
            t.cache_ttl_s = 0.0  # every entry is stale by the TTL
            url = t._url("/search/issues", {"q": "x"})
            t._cache_put(url, 200, {"total_count": 11})
            # the fetch is rate limited
            t._fetch = lambda path, params: (429, {})
            status, body = t.get_json("/search/issues", {"q": "x"})
            self.assertEqual(status, 200)
            self.assertEqual(body, {"total_count": 11},
                             "a day-old reading beats no reading; its read_at says when")

    def test_a_token_file_is_read_from_its_first_line(self):
        with tempfile.TemporaryDirectory() as scratch:
            f = Path(scratch) / "token"
            f.write_text("ghp_secret\nignored second line\n", encoding="utf-8")
            self.assertEqual(Transport._read_token_file(str(f)), "ghp_secret")
            self.assertIsNone(Transport._read_token_file(str(Path(scratch) / "absent")))

    def test_an_absent_token_file_is_not_an_error(self):
        """A credential that is not there must not crash the run; it must lower the ceiling."""
        t = Transport.__new__(Transport)
        t.gh = None
        t._gh_bin = None
        t.cache_dir = None
        t.cache_ttl_s = 3600
        t.token = Transport._read_token_file("/nonexistent/token")
        self.assertIsNone(t.token)


class TestReadinessSurfaces(unittest.TestCase):
    """The readiness floor asks the API for a PATH. A wrong path is a repo that is
    correctly configured and reported missing — measured 2026-11-12 on the flagship:
    14/15 with every file present, `pr_template` the only gap, because the file was
    named `.github/PULL_REQUEST_TEMPLATE.md` the way GitHub documents it while the
    surface list names the bare `.github/PULL_REQUEST_TEMPLATE`."""

    class _Resp:
        def __init__(self, codes): self.codes = codes
        def get_json(self, path): return (self.codes.pop(0) if self.codes else 404), {}

    def test_a_conventional_extension_matches(self):
        from readiness import _path_exists

        class Gh:
            owner = "ishan-parihar"
            def __init__(self): self.t = self
            def get_json(self, path): return (200 if "PULL_REQUEST_TEMPLATE.md" in path else 404), {}

        self.assertTrue(_path_exists(Gh(), "a-repo", ".github/PULL_REQUEST_TEMPLATE"))
        self.assertFalse(_path_exists(Gh(), "a-repo", ".github/ISSUE_TEMPLATE"))

    def test_the_bare_path_matches_too(self):
        from readiness import _path_exists

        class Gh:
            owner = "ishan-parihar"
            def __init__(self): self.t = self
            def get_json(self, path): return (200 if path.endswith("ISSUE_TEMPLATE") else 404), {}

        self.assertTrue(_path_exists(Gh(), "a-repo", ".github/ISSUE_TEMPLATE"))

class TestMeasured(unittest.TestCase):
    def setUp(self):
        self.gh = _gh(search={
            f"author:{OWNER} type:pr is:merged -user:{OWNER}": {"total_count": 37},
        })

    def test_a_search_that_matches_counts(self):
        reading = self.gh.prs_merged_external(365)
        self.assertTrue(reading.measured)
        self.assertEqual(reading.value, 37)
        self.assertIn("-user:" + OWNER, reading.detail)

    def test_the_query_excludes_its_own_repositories(self):
        reading = self.gh.prs_merged_external(365)
        self.assertIn(f"-user:{OWNER}", reading.detail,
                      "without the exclusion a maintainer's own merge traffic would count")

    def test_an_unreachable_surface_reports_unmeasured_with_the_reason(self):
        gh = _gh(dead={"type:pr is:merged"})
        reading = gh.external_contributors("example", 365)
        self.assertFalse(reading.measured)
        self.assertIsNone(reading.value)
        self.assertIn("unreachable", reading.detail)

    def test_a_surface_that_answers_zero_is_a_measurement_not_an_unreachable_one(self):
        """A repository with no external merges is genuinely at zero; only silence is unknown."""
        gh = _gh()
        reading = gh.external_contributors("example", 365)
        self.assertTrue(reading.measured)
        self.assertEqual(reading.value, 0)

    def test_unmeasured_is_never_zero(self):
        """The invariant the whole instrument rests on: a missing reading is not a failing one."""
        reading = unmeasured("some.metric", "surface unreachable")
        self.assertIsNone(reading.value)
        self.assertFalse(reading.measured)

    def test_the_reading_carries_its_source_and_timestamp(self):
        reading = self.gh.prs_merged_external(365)
        self.assertTrue(reading.source.startswith("https://github.com/search?q="))
        self.assertTrue(reading.read_at)


class TestContributors(unittest.TestCase):
    def test_counted_by_author_identity_not_by_pull_request(self):
        gh = _gh(search={
            f"repo:{OWNER}/example type:pr is:merged": {
                "total_count": 5,
                "items": [
                    {"user": {"login": "a"}, "title": "one"},
                    {"user": {"login": "a"}, "title": "two"},
                    {"user": {"login": "b"}, "title": "three"},
                    {"user": {"login": OWNER}, "title": "mine"},
                    {"user": {"login": "b"}, "title": "four"},
                ],
            },
        })
        reading = gh.external_contributors("example", 365)
        self.assertEqual(reading.value, 2, "five PRs, four authors, but only two external ones")
        self.assertNotIn(OWNER, reading.detail)


class TestLedger(unittest.TestCase):
    def setUp(self):
        self.goal = load_goal()
        self.gh = _gh(
            search={f"author:{OWNER} type:pr is:merged -user:{OWNER}": {"total_count": 37}},
            dead={f"repo:{OWNER}/example type:pr is:merged"},
        )

    def test_the_gap_names_the_shortfall(self):
        rows = measure(self.goal, self.gh, None)
        row = next(r for r in rows if r.criterion.id == "external_prs")
        self.assertEqual(row.verdict, "SHORT")
        self.assertEqual(row.shortfall, 63)

    def test_a_manual_metric_is_marked_as_read_by_hand(self):
        rows = measure(self.goal, self.gh, None)
        row = next(r for r in rows if r.criterion.id == "manual_metric")
        self.assertTrue(row.restated)
        self.assertEqual(row.value, 612)
        self.assertIn("read by hand", row.reading.detail)

    def test_the_unreachable_row_is_unmeasured_not_zero(self):
        rows = measure(self.goal, self.gh, None)
        row = next(r for r in rows if r.criterion.id == "unreachable_metric")
        self.assertIsNone(row.value)
        self.assertEqual(row.verdict, "UNMEASURED")
        self.assertIsNone(row.shortfall)
        self.assertIsNone(row.met)

    def test_the_report_warns_that_unmeasured_is_not_a_pass(self):
        rows = measure(self.goal, self.gh, None)
        text = gap_report(self.goal, rows)
        self.assertIn("unmeasured", text.lower())
        self.assertIn("not a pass", text.lower())

    def test_every_rendered_claim_links_to_its_surface(self):
        rows = measure(self.goal, self.gh, None)
        text = reviewer_packet(self.goal, rows, evidence=[])
        self.assertIn("](https://github.com/search?q=", text)
        self.assertIn(OWNER + "/example/network/dependents", text)
        self.assertIn("read by hand", text)

    def test_the_json_export_carries_the_provenance(self):
        rows = measure(self.goal, self.gh, None)
        payload = to_json(self.goal, rows)
        self.assertEqual(payload["summary"]["met"], 1)
        self.assertEqual(payload["summary"]["short"], 1)
        self.assertEqual(payload["summary"]["unmeasured"], 1)
        for crit in payload["criteria"]:
            self.assertIn("source", crit)
            self.assertIn("read_at", crit)
            self.assertIn("metric", crit)


class TestReadiness(unittest.TestCase):
    CONTENTS = {"LICENSE", "README.md", "CONTRIBUTING.md", "genome.toml",
                ".github/ISSUE_TEMPLATE", ".github/PULL_REQUEST_TEMPLATE",
                "CODE_OF_CONDUCT.md", "SECURITY.md"}
    # The label search is a different query, so the fake must be told it separately:
    # the funnel's entry tag is measured, not assumed.
    # The label search is a different query, so the fake must be told it separately — and the
    # issue it returns must be a ROUTED FIX, because the floor now reads the issue and not the
    # label. Measured 2026-11-12: the check counted open issues carrying the label, which a
    # placeholder satisfies; the floor exists for "the funnel's entry tag for a routed fix", and
    # a routed fix carries the reproduction, the file to change, and the test that must pass.
    ROUTED = {"body": "## What is wrong\n\n## How to reproduce it\n\n"
                      "## Which file should change\n\n## The test that must pass\n"}
    FULL = {"search": {'label:"good first issue"': {"total_count": 4, "items": [ROUTED]}}}

    def test_a_labelled_but_empty_issue_does_not_pass_the_floor(self):
        """The floor reads the ISSUE, not the label.

        Measured 2026-11-12: the check counted open issues carrying the label, so a repository
        could pass the floor by labelling an empty issue — and the surface exists for exactly
        one reason, "the funnel's entry tag for a routed fix". A routed fix carries the
        reproduction, the file to change, and the test that must pass.
        """
        empty = {"search": {'label:"good first issue"': {"total_count": 4, "items": [{"body": "please fix"}]}}}
        gh = _gh(contents=self.CONTENTS, **empty)
        result = audit_repo(gh, "example")
        self.assertFalse(result.present["good_first_issue"],
                         "a label is not a routed fix")
        # and the score says so: the floor's REQUIRED surfaces are the four (licence, readme,
        # contributing, genome) — the rest are WEIGHTED, so a repository missing one of them
        # still "passes" the floor and scores one short. The score is where the absence shows.
        self.assertEqual(result.score, sum(WEIGHTS.values()) - WEIGHTS["good_first_issue"])
        self.assertIn("good_first_issue", result.missing)

    def test_the_floor_is_licence_readme_contributing_and_genome(self):
        gh = _gh(contents=self.CONTENTS, **self.FULL)
        result = audit_repo(gh, "example")
        self.assertTrue(result.passed)
        self.assertEqual(result.score, sum(WEIGHTS.values()))
        self.assertEqual(result.missing, [])

    def test_a_repo_missing_a_licence_fails_the_floor(self):
        gh = _gh(contents={"README.md", "CONTRIBUTING.md", "genome.toml"}, **self.FULL)
        result = audit_repo(gh, "example")
        self.assertFalse(result.passed, "no licence, so no downstream, so no distribution (law 3)")
        self.assertIn("license", result.missing)

    def test_the_fix_list_is_ordered_by_weight(self):
        gh = _gh(contents={"README.md"})
        result = audit_repo(gh, "example")
        fixes = result.fix_list()
        # only README and the three default topics are present; the rest are owed
        self.assertEqual(len(fixes), len(WEIGHTS) - 2)
        self.assertEqual(fixes[0].split(":")[0], "license")
        self.assertEqual(fixes[1].split(":")[0], "contributing")

    def test_topics_need_three_not_one(self):
        gh = _gh(contents=self.CONTENTS, repo={"stargazers_count": 0, "topics": ["only-one"]})
        result = audit_repo(gh, "example")
        self.assertFalse(result.present["topics"])


if __name__ == "__main__":
    unittest.main()
