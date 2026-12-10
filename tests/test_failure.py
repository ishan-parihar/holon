"""Why a run failed must be on the run, not only in a log file.

Measured on the live instance on 2026-11-06: 362 failed and timed out runs, 341 of them failures,
and the cause of every one of them was in a log file under the instance. The terrain audit read
them by hand and found four causes behind them — 263 permission faults, 40 route timeouts, 23
missing libraries, a handful of configuration and deadline cases. Nothing the operator could use
showed that: the Command Center's run ledger rendered a wall of "failed", the native `holon_run`
returned a raw log tail, and the incident the kernel opened for a stage that kept failing carried a
decision model's guess ("Likely cause (decision model, 89%)") instead of a measurement.

So the kernel reads the run's own log once, when the run ends, and writes what it says on the run
row. These guards hold that: the class is written, it is the vocabulary's, the evidence quotes the
signature that decided it, and the two deadline cases stay apart.
"""

import json
import os
import shutil
import subprocess
import pathlib
import tempfile
import unittest
from pathlib import Path

from holon.core import vocab
from holon.core.db import write_txn
from holon.execution import failure
from tests.helpers import KernelCase

ROOT = Path(__file__).resolve().parents[1]


class TheClassifier(KernelCase):
    """The rules, against the log lines the live corpus actually carried."""

    def _log(self, text, name="driver.log"):
        run_dir = self.home.run_dir("run_probe")
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / name
        path.write_text(text)
        return path

    def test_every_class_it_can_return_is_one_the_vocabulary_carries(self):
        """Law 5: the enumeration lives in one place. A class the vocabulary does not carry is a
        second vocabulary, and the next reader has to guess which one is the law."""
        logs = [
            "Permission denied (os error 13)",
            'Error: Provider API error: HTTP 504 - {"code":"upstream_timeout"}',
            "error while loading shared libraries: libonnxruntime.so.1.24.4",
            "Error: Configuration error: Invalid TOML in '/x/observe.toml'",
            '{"reason":"tool aft_bash has neither an allow entry nor a standing grant"}',
            "--- stdout ---\n\n--- stderr ---\ntimed out after 1800s",
            "--- stdout ---\nhello\n--- stderr ---\ndriver timed out after 3600s",
            "nothing to see here",
        ]
        for text in logs:
            cls, _ = failure.classify_log(self._log(text))
            self.assertIn(cls, vocab.FAILURE_CLASSES,
                          f"the classifier returned {cls!r}, which the vocabulary does not carry")

    def test_a_permission_fault_and_a_refused_tool_call_are_different_causes(self):
        """Measured 2026-11-06: a log can carry BOTH — a harness that could not spawn a
        subprocess and a policy that refused its calls. The class must be the fault, and the
        evidence must quote the line that decided it: an operator who reads a refusal and fixes
        the policy when the binary was not executable has fixed the wrong thing."""
        log = self._log(
            'WARN AFT bridge unavailable at startup, error: Agent error: aft: failed to spawn '
            'subprocess: Permission denied (os error 13)\n'
            '{"policy_rule":"policy.json:escalate","reason":"tool aft_bash has neither an allow '
            'entry nor a standing grant and the seat is in lockdown mode"}\n')
        cls, evidence = failure.classify_log(log)
        self.assertEqual(cls, "permission")
        self.assertIn("Permission denied", evidence)
        self.assertNotIn("standing grant", evidence)

    def test_a_harness_that_never_spoke_is_not_one_that_spoke_and_ran_out_of_time(self):
        """The two deadline cases are different repairs: "it never started working" and "it worked
        and did not finish". Measured on the live corpus, the current fleet's failures are the
        first — four Harness runs whose stdout was empty and whose stderr said the deadline."""
        silent = self._log("$ dsh --profile holon '...'\n[cwd] /x\n[exit] 124\n"
                           "--- stdout ---\n\n--- stderr ---\ntimed out after 1800s\n")
        self.assertEqual(failure.classify_log(silent)[0], "no_output")
        spoke = self._log("$ dsh --profile holon '...'\n[cwd] /x\n[exit] 124\n"
                          "--- stdout ---\nI am thinking about it\n--- stderr ---\ntimed out after 1800s\n")
        self.assertEqual(failure.classify_log(spoke)[0], "deadline")

    def test_a_log_longer_than_the_window_still_counts_as_spoke(self):
        """The stdout section can start before the window this read covers — measured on a 453 KB
        log whose stdout section ended 8 KB from the end. Reading only the tail must not turn a
        harness that worked into one that never spoke."""
        body = "x" * 20000 + "\n--- stderr ---\ndriver timed out after 3600s\n"
        log = self._log("--- stdout ---\n" + body)
        self.assertEqual(failure.classify_log(log)[0], "deadline")

    def test_a_log_that_is_not_there_is_not_a_log_that_says_nothing(self):
        """Twelve runs on the live instance carry a log_path whose file was collected. The operator
        has to be able to tell "the log is gone" from "the log does not say"."""
        cls, evidence = failure.classify_log(self.home.run_dir("run_gone") / "driver.log")
        self.assertEqual(cls, "unknown")
        self.assertIn("not there", evidence)

    def test_an_empty_log_is_not_a_log_that_says_nothing_either(self):
        """THREE DISTINCT STATES, and this rule used to collapse two of them.

        `classify_log` returned ("unknown", "") for a ZERO-BYTE log -- the same answer it gives for
        a log that exists, was read, and matched no pattern. Different repairs: a log that says
        nothing is a harness that wrote and hit something unwritten; an EMPTY log is a driver that
        produced no line at all, so the reporter is elsewhere (the run was closed before anything
        was written, or the child died first).

        MEASURED LIVE 2026-11-24: `run_01M85ZEDCJPDMZD1KEXGY99FE9` failed with `exit_code IS NULL`,
        a zero-byte driver.log and class `unknown`, so a run nothing wrote was classified the same
        as a run that wrote something unexplained. `no_output` already exists in the vocabulary, so
        this changes which word is written, not what a reader must know.
        """
        d = tempfile.mkdtemp()
        empty = pathlib.Path(d) / "driver.log"
        empty.write_text("")
        cls, evidence = failure.classify_log(empty)
        self.assertEqual("no_output", cls,
                         "a driver that wrote nothing must not read as a driver that said nothing")
        self.assertIn("empty", evidence)

        # and a log that DOES have content but matches nothing is still `unknown` — with
        # evidence that says it was LOOKED AT (hardening wave A: "" stored NULL evidence,
        # which the sweep reads as never-classified and re-reads every heartbeat forever)
        other = pathlib.Path(d) / "other.log"
        other.write_text("some output\nwith no signature the patterns know\n")
        cls, evidence = failure.classify_log(other)
        self.assertEqual(cls, "unknown")
        self.assertTrue(evidence, "a readable unmatched log is a settled answer, not a blank")


class TheRunCarriesItsCause(KernelCase):
    """The write: the class lands on the run row, and every reader sees it."""

    def _failed_run(self, log_text):
        work = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=work["id"])
        self.assertIsNotNone(claimed, "a plan stage was claimable")
        run_id = claimed.run["id"]
        run_dir = self.home.run_dir(run_id)
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "driver.log").write_text(log_text)
        self.k.work.set_run_paths(run_id, str(run_dir / "BRIEF.md"), str(run_dir / "driver.log"))
        self.k.work.release(run_id, "failed", "the harness died")
        return run_id

    def test_a_failed_run_carries_the_cause_read_from_its_own_log(self):
        run_id = self._failed_run(
            "$ dsh --profile holon '...'\n[cwd] /x\n[exit] 1\n"
            "--- stdout ---\n\n--- stderr ---\n"
            "Error: failed to spawn subprocess: Permission denied (os error 13)\n")
        row = self.k.work.get_run(run_id)
        self.assertEqual(row["status"], "failed")
        self.assertEqual(row["failure_class"], "permission",
                         "the run row does not say why it failed")

    def test_the_deciding_line_is_kept_beside_the_class(self):
        """`_close_run` discarded it: `cls, _evidence = classify_log(...)`. That was survivable only
        while the log file survived, and `gc` collects the run directory of closed work — so the
        class outlived the evidence and became an assertion nobody could check. The line the class
        was read from now rides on the row (0030)."""
        run_id = self._failed_run(
            "--- stdout ---\n\n--- stderr ---\n"
            "Error: failed to spawn subprocess: Permission denied (os error 13)\n")
        evidence = self.k.work.get_run(run_id)["failure_evidence"]
        self.assertTrue(evidence, "the evidence is on the row, not only in the log")
        self.assertIn("Permission denied", evidence)
        # and it survives the log being collected: this is the whole point of keeping it
        log = self.k.work.get_run(run_id)["log_path"]
        if log and Path(log).exists():
            Path(log).unlink()
        self.assertEqual(self.k.work.get_run(run_id)["failure_class"], "permission")
        self.assertIn("Permission denied", self.k.work.get_run(run_id)["failure_evidence"])

    def test_run_log_prints_a_short_log_once(self):
        """`lines[:head]` and `lines[-tail:]` each run off their own end, so a file shorter than
        head+tail was printed TWICE with no marker. Measured on the live instance: 587 of 713 run
        logs (82%, median 88 lines) are under the default 240 — so this was the common case."""
        import io
        from contextlib import redirect_stdout
        from holon.cli import main
        run_id = self._failed_run("--- stderr ---\nboom\n")
        buf = io.StringIO()
        with redirect_stdout(buf):
            main(["--home", str(self.home.root), "--json", "run", "log", run_id, "--tail", "200"])
        text = json.loads(buf.getvalue())["text"]
        body = [ln for ln in text.splitlines() if ln.strip()]
        self.assertEqual(len(body), len(set(body)),
                         f"a short log is shown once: {body}")

    def test_the_run_command_shows_the_cause_too(self):
        """`holon run show` is what the native `holon_run` tool calls: the class has to be on that
        answer, or the agent still has to read the log itself."""
        run_id = self._failed_run(
            "--- stdout ---\n\n--- stderr ---\n"
            "Error: Provider API error: HTTP 504 - {\"code\":\"upstream_timeout\"}\n")
        out = self._cli(["run", "show", run_id])
        self.assertEqual(out["run"]["failure_class"], "route_timeout")

    def _cli(self, argv):
        """The kernel's own command line, the way the native tool calls it."""
        import io
        import json
        from contextlib import redirect_stdout

        from holon.cli import main
        buf = io.StringIO()
        with redirect_stdout(buf):
            main(["--home", str(self.home.root), "--json"] + argv)
        return json.loads(buf.getvalue())

    def test_a_succeeded_run_carries_no_cause(self):
        work = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=work["id"])
        run_dir = self.home.run_dir(claimed.run["id"])
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "driver.log").write_text("all good\n")
        self.k.work.set_run_paths(claimed.run["id"], str(run_dir / "BRIEF.md"), str(run_dir / "driver.log"))
        self.k.work.release(claimed.run["id"], "succeeded", "done")
        self.assertIsNone(self.k.work.get_run(claimed.run["id"])["failure_class"])

    def _chair_cli(self, argv):
        """The command line as the Chair: `run classify` is a write, so it is the Chair's to run."""
        import io
        from contextlib import redirect_stdout

        from holon.cli import main

        if not self.k.auth.chair_key_path().exists():
            self.k.auth.init_chair_key()
        buf = io.StringIO()
        with redirect_stdout(buf):
            main(["--home", str(self.home.root), "--json"] + argv)
        return json.loads(buf.getvalue())

    def test_the_sweep_classifies_the_runs_that_failed_before_the_rule_existed(self):
        """The corpus the Command Center's Cause column was built to explain: 362 failed runs,
        every one written before the rule landed. The column was there, and empty — the surface
        was built and the evidence was not behind it."""
        run_id = self._failed_run(
            "--- stdout ---\n\n--- stderr ---\n"
            "Error: failed to spawn subprocess: Permission denied (os error 13)\n")
        with write_txn(self.k.work.conn):
            self.k.work.conn.execute("UPDATE runs SET failure_class=NULL WHERE id=?", (run_id,))
        self.assertIsNone(self.k.work.get_run(run_id)["failure_class"])

        out = self._chair_cli(["run", "classify"])

        self.assertEqual(out["classified"], 1, "the sweep did not reach the run that failed first")
        self.assertEqual(out["classes"], {"permission": 1})
        self.assertEqual(self.k.work.get_run(run_id)["failure_class"], "permission")

    def test_the_sweep_never_overwrites_a_class_the_kernel_wrote_when_the_run_ended(self):
        run_id = self._failed_run(
            "--- stdout ---\n\n--- stderr ---\n"
            "Error: failed to spawn subprocess: Permission denied (os error 13)\n")
        out = self._chair_cli(["run", "classify"])
        self.assertEqual(out["classified"], 0, "the sweep rewrote a class that was already there")
        self.assertEqual(self.k.work.get_run(run_id)["failure_class"], "permission")


class TheIncidentNamesTheMeasuredCause(KernelCase):
    """The incident is what the organization acts on. It must carry a measurement."""

    def test_the_incident_names_the_measured_cause_and_not_a_models_guess(self):
        """Measured 2026-11-06 on the live instance: the incidents read "Likely cause (decision
        model, 89%): environment: a missing tool, file, permission, credential or network path" —
        a guess, while the corpus said 263 of the failures were one permission fault. The kernel
        now knows, so the incident says so — and it says so with the decision model OFF, because a
        measurement does not need a model to be believed."""
        work = self.add(dept="eng")
        for _ in range(3):  # `run_failures_for_incident` is 3
            claimed = self.k.claim("plan", self.hod, task_id=work["id"])
            self.assertIsNotNone(claimed, "the plan stage was claimable again")
            run_dir = self.home.run_dir(claimed.run["id"])
            run_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "driver.log").write_text(
                "--- stdout ---\n\n--- stderr ---\n"
                "Error: failed to spawn subprocess: Permission denied (os error 13)\n")
            self.k.work.set_run_paths(claimed.run["id"], str(run_dir / "BRIEF.md"),
                                      str(run_dir / "driver.log"))
            self.k.work.release(claimed.run["id"], "failed", "the harness died")
        opened = self.k._incidents([])
        incidents = [i for i in opened if "runs keep failing" in str(i.get("title", ""))]
        self.assertTrue(incidents, f"no incident was opened for the failing stage: {opened}")
        intent = str(self.k.work.get(incidents[0]["incident"])["intent"])
        self.assertIn("Measured cause: permission", intent)
        self.assertNotIn("Likely cause (decision model", intent)


class TheCommandCenterShowsTheCause(KernelCase):
    """The seam: the kernel writes the cause, the Command Center's own query reads it.

    An interface package is done only when one test crosses the seam with the other side's real
    artifact — so this runs the dashboard's own SQL against a real instance the kernel wrote.
    """

    def test_the_runs_page_reads_the_cause_from_the_kernel(self):
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        if shutil.which("sqlite3") is None:
            self.skipTest("sqlite3 is not installed")
        work = self.add(dept="eng")
        claimed = self.k.claim("plan", self.hod, task_id=work["id"])
        run_dir = self.home.run_dir(claimed.run["id"])
        run_dir.mkdir(parents=True, exist_ok=True)
        (run_dir / "driver.log").write_text(
            "--- stdout ---\n\n--- stderr ---\n"
            "Error: failed to spawn subprocess: Permission denied (os error 13)\n")
        self.k.work.set_run_paths(claimed.run["id"], str(run_dir / "BRIEF.md"), str(run_dir / "driver.log"))
        self.k.work.release(claimed.run["id"], "failed", "the harness died")
        self.k.close()  # the read-only reader must not race the writer

        script = """
import { runRows } from '__LIB__/query.js';
import { Holon } from '__LIB__/holon.js';
const holon = new Holon({ home: process.env.HOLON_HOME, command: ['/bin/true'], timeoutMs: 5000,
  actionTimeoutMs: 5000, cacheTtlMs: 0, allowActions: false, refreshMs: 20000,
  dshHome: process.env.HOLON_HOME, configPath: '' }, process.env);
const { rows } = await runRows(holon, { limit: 50 });
const row = rows.find((r) => r.status === 'failed');
console.log(JSON.stringify({ found: Boolean(row), cause: row && row.failure_class }));
"""
        lib = (ROOT / "adapters" / "deepseek-harness" / "dashboard" / "lib").as_uri()
        with tempfile.TemporaryDirectory(prefix="holon-dashboard-cause-") as tmp:
            path = Path(tmp) / "guard.mjs"
            path.write_text(script.replace("__LIB__", lib))
            out = subprocess.run([node, str(path)], capture_output=True, text=True, timeout=120,
                                 env={**os.environ, "HOLON_HOME": str(self.home.root)})
        self.assertEqual(out.returncode, 0, out.stderr[-2000:])
        got = json.loads(out.stdout.strip().splitlines()[-1])
        self.assertTrue(got["found"], f"the run ledger did not carry the failed run: {got}")
        self.assertEqual(got["cause"], "permission")


class ResultLandedIsNotAFailureCase(unittest.TestCase):
    """A run the harness says SUCCEEDED must not be written down as an unexplained failure.

    MEASURED LIVE 2026-11-22: four runs failed with `failure_class` NULL, whose logs end with the
    harness reporting `[stopped: the run's result was already in]` and `[flush on a closed handle]`.
    The agent had submitted; the driver stopped; the run was recorded `failed`. That is a success
    the kernel wrote down as a failure, and because nothing classified it, it sat in the
    unexplained bucket where nobody could count it -- the exact shape objective 5 exists to remove.
    """

    def setUp(self):
        import tempfile
        self._d = tempfile.TemporaryDirectory()
        self.tmp = self._d.name

    def tearDown(self):
        self._d.cleanup()

    def _log(self, text):
        p = Path(self.tmp) / "driver.log"
        p.write_text(text)
        return str(p)

    def test_the_harness_saying_the_result_landed_is_a_class(self):
        from holon.execution.failure import classify_log
        log = self._log("some work\n\n[stopped: the run's result was already in]\n")
        cls, ev = classify_log(log)
        self.assertEqual(cls, "result_landed")
        self.assertIn("already in", ev)

    def test_the_closed_handle_form_is_the_same_class(self):
        from holon.execution.failure import classify_log
        log = self._log(
            'dsh: session "s1": flush on a closed handle\n'
                        "[stopped: the run's result was already in]\n")
        self.assertEqual(classify_log(log)[0], "result_landed")

    def test_a_genuinely_silent_log_stays_unknown(self):
        """The class must not swallow the case it cannot explain -- an unknown that reads as a
        success would be worse than the gap it closes."""
        from holon.execution.failure import classify_log
        log = self._log("I am thinking about it\n\n")
        self.assertEqual(classify_log(log)[0], "unknown")

    def test_the_class_is_in_the_vocabulary(self):
        """A class the vocab does not carry is normalised back to unknown, so a pattern that
        names a class nobody declared would look like a fix and change nothing."""
        from holon.core import vocab
        self.assertIn("result_landed", vocab.FAILURE_CLASSES)


class ScriptLaneFailuresClassifyCase(unittest.TestCase):
    """A script the kernel ran that exited non-zero is a `command_error`, and the sweep must see it.

    MEASURED LIVE 2026-11-22: 207 failed runs had a present, short log ending with the kernel's own
    `[exit] N` line and a shell diagnostic -- `company-kb-regrade.sh: line 12: HOME: unbound
    variable` -- and classified `unknown` forever. Every pattern the classifier had modelled a
    HARNESS; a script lane has no harness. An unknown failure earns an agent's retries, so a
    deterministic script failure was retried as if it were a flaky route.
    """

    def setUp(self):
        import tempfile
        self._d = tempfile.TemporaryDirectory()
        self.tmp = self._d.name

    def tearDown(self):
        self._d.cleanup()

    def _log(self, text):
        p = Path(self.tmp) / "driver.log"
        p.write_text(text)
        return str(p)

    def test_a_nonzero_exit_line_is_a_command_error(self):
        from holon.execution.failure import classify_log
        log = self._log("$ bash dept/scripts/x.sh\n[cwd] /x\n[exit] 1\n"
                        "x.sh: line 12: HOME: unbound variable\n")
        cls, ev = classify_log(log)
        self.assertEqual(cls, "command_error")
        self.assertIn("[exit] 1", ev)

    def test_exit_zero_is_not_a_failure(self):
        """`[exit] 0` is a success and must not be swept into the failure classes."""
        from holon.execution.failure import classify_log
        log = self._log("$ bash x.sh\n[exit] 0\nall done\n")
        self.assertNotEqual(classify_log(log)[0], "command_error")

    def test_a_harness_failure_still_wins_over_the_exit_line(self):
        """Order matters: a harness that ran and hit a permission fault names the permission, not
        its own exit status, because that is the repair."""
        from holon.execution.failure import classify_log
        log = self._log("[exit] 1\nPermission denied (os error 1)\n")
        self.assertEqual(classify_log(log)[0], "permission")


class TheDriverSpeaksAboutFateTheBodySpeaksAboutProseCase(unittest.TestCase):
    """"The result was already in" is the DRIVER's statement about the run's fate, and outranks a
    phrase the body wrote.

    MEASURED LIVE 2026-11-23. 18 of the 124 failed runs whose log says the result landed were
    classed `permission` instead. Every occurrence of "permission denied" in those logs is the
    AGENT'S OWN PROSE -- quoting a memory record, or reasoning about a refusal it had already
    worked around. One plan run says it outright ("an ACL/seat denial, not a mode denial"), re-ran
    the probe as separate calls, recorded the refusal, and submitted. The classifier read the phrase
    as the cause of death and named a permission fault that never happened.

    The rule: a class the driver states about the run's fate beats a phrase the agent wrote about
    something else. Prose quotes.
    """

    def _log(self, text):
        import tempfile
        d = tempfile.mkdtemp()
        p = Path(d) / "driver.log"
        p.write_text(text)
        return p

    def test_a_landed_result_outranks_a_phrase_the_body_quoted(self):
        from holon.execution import failure
        p = self._log(
            "dsh: reasoning:\n"
            "Memory says 'permission denied at 75258 bytes'. Let me verify.\n"
            "stat says -rw-r-xr-- so other has read: it was an ACL denial, not a mode denial.\n"
            "Re-ran the probe as separate calls and recorded the refusal.\n"
            "Let me submit.\n"
            "[stopped: the run's result was already in]\n")
        self.assertEqual(failure.classify_log(str(p))[0], "result_landed")

    def test_a_genuine_permission_fault_is_still_permission(self):
        """The other half: this must not become a way to lose a real fault. No landed-result marker,
        so the permission signature stands."""
        from holon.execution import failure
        p = self._log("bash: holon.toml: Permission denied\n[exit] 1\n")
        self.assertEqual(failure.classify_log(str(p))[0], "permission")

    def test_the_marker_is_checked_before_the_permission_signature(self):
        """The ordering is the fix, so it gets its own assertion -- a reorder would silently restore
        the defect."""
        from holon.execution import failure
        order = [c for c, _ in failure._PATTERNS]
        self.assertLess(order.index("result_landed"), order.index("permission"),
                        "the driver's statement about the run's fate must be read before a phrase "
                        "the body may have quoted")


class TheRunsOwnExitIsNotALineInItsBody(KernelCase):
    """`command_error` read any `[exit] N` in the log; only the DRIVER's line is the run's exit.

    MEASURED LIVE 2026-11-25 on the estate: 415 driver logs carry a bare `$ ...`/`[cwd]`/`[exit] 1`
    header from an inner bash probe the body ran, against 110 carrying a real timeout (124). The
    classifier's own comment (failure.py:61) documents the shape -- an agent's inner probe failing
    marked the whole run -- and the fix landed on `rate_limit` (anchored on the driver's `dsh:`
    prefix) but never on `command_error`. 33 of 71 gated gates ride on the class.

    THE FIX, and why it is not a heuristic: both writers put the run's exit on the line immediately
    after `[cwd]`, in the log's HEADER. That is a position, not a guess. `dream.py:110` already
    reads the first match of `^\\[exit\\]\\s+(-?\\d+)$`, which is the same header line -- this
    reuses that shape rather than inventing a second one.
    """

    def _log(self, body_stdout: str, exit_code: int = 1) -> str:
        """The log a driver writes: header, then the body's own output."""
        return (f"$ the-agent-command\n[cwd] /tmp/work\n[exit] {exit_code}\n"
                f"--- stdout ---\n{body_stdout}\n--- stderr ---\n")

    # THE HEADER-ANCHOR IDEA WAS FALSIFIED, not merely wrong. It would have read only the DRIVER's
    # `[exit]` line and ignored a body line -- the shape failure.py:61 describes. It could not work:
    # `classify_log` reads only the TAIL (`_read_tail`), so the header is not in the text for any
    # real log. MEASURED on the live estate's 2428 driver logs, header-exit vs body-mention: 579 logs
    # matched the old pattern, 577 match the header-anchored one, and 413 of the 415 bare `[exit] 1`
    # bodies sit in runs whose OWN exit was 1 -- so the run really did fail and the class was right.
    # A second measurement falsified the premise I took this round from: the class named the run's
    # real failure, and 33 gated subjects ride on genuine failures, not on probe noise.
    def test_the_class_names_the_runs_own_exit_not_a_body_line_in_the_tail(self):
        kind, _ = failure.classify_log(self._write(self._log("", exit_code=2)))
        self.assertEqual(kind, "command_error", "the driver's exit is the run's exit")

    def test_the_drivers_own_nonzero_exit_is_a_command_error(self):
        kind, _ = failure.classify_log(self._write(self._log("", exit_code=1)))
        self.assertEqual(kind, "command_error", "the driver's exit is the run's exit")

    def test_a_real_timeout_is_not_a_command_error(self):
        kind, detail = failure.classify_log(self._write(self._log("", exit_code=124)))
        self.assertNotEqual(kind, "command_error", f"124 is a timeout, classified {kind}: {detail}")

    def test_a_kill_from_outside_is_not_a_command_error(self):
        kind, _ = failure.classify_log(self._write(self._log("", exit_code=143)))
        self.assertNotEqual(kind, "command_error", "143 is a signal death, not a command fault")

    def _write(self, text: str) -> str:
        from pathlib import Path
        import tempfile
        p = Path(tempfile.mkdtemp()) / "driver.log"
        p.write_text(text)
        return str(p)


class TheClassifierTableHasOneEntryPerClass(unittest.TestCase):
    """Six classes were listed twice, and the copy with the fix never ran.

    `failure._PATTERNS` listed `route_timeout`, `permission`, `missing_dependency`,
    `invalid_configuration`, `tools_refused` and `command_error` TWICE — 14 entries for 8 classes.
    `classify_log` walks the tuple in order and returns on the FIRST match, so the second copy was
    unreachable dead code. That is not a cosmetic duplication: the two `command_error` entries
    carry DIFFERENT patterns.

      the FIRST entry, which ran: unanchored, ``^[exit] ...``, exit range bounded
      (?!0|12[4-6]|1[2-9][0-9]).
      the SECOND entry, which did not: anchored on the driver's own header line,
      ``[cwd]`` then ``[exit]``, and excluding only 124/125/126

    The second is the one BOTH fixes landed in — the `[cwd]` header anchor, so a body's own inner
    bash probe that printed `[exit] 1` cannot mark the whole run, and the bounded exit range, so a
    signal death (143/137/139) is not read as a command fault. MEASURED LIVE on the historical
    corpus: 415 driver logs carry the inner-probe shape against 110 real timeouts, and 33 of 71
    gated gates rode on it. The fix was written and then never executed.

    MEASURED ON THIS ESTATE BEFORE THE FIX: of 1,080 failed/timeout runs, **0** matched the
    unanchored pattern alone and 573 matched both — so the historical hazard is not live TODAY (the
    driver's current format always writes the `[cwd]` header before its own `[exit]`). The defect is
    latent, which is why this row is a duplication fix and not an incident.
    """

    def test_one_entry_per_class_in_the_order_of_specificity(self):
        from holon.execution.failure import _PATTERNS
        names = [c for c, _ in _PATTERNS]
        dupes = sorted(n for n in set(names) if names.count(n) > 1)
        self.assertEqual([], dupes,
                         f"a class listed twice is a class whose second entry never runs: "
                         f"{dupes}")

    def test_the_surviving_command_error_pattern_is_anchored_on_the_header(self):
        """The anchored pattern is the one both fixes landed in, so it is the one that must
        survive. If this ever reverts, the inner-probe hazard returns silently."""
        from holon.execution.failure import _PATTERNS
        pat = next(p for c, p in _PATTERNS if c == "command_error").pattern
        self.assertIn("\\[cwd\\]", pat,
                      "the command_error signature must be anchored on the driver's own "
                      "[cwd] header line, so a body's inner `[exit] N` probe cannot mark the run")

    def test_a_multiline_pattern_still_quotes_its_own_line(self):
        """The reason the anchored entry could not be landed: `_evidence` searched the log LINE by
        line, so a pattern spanning `[cwd]` and `[exit]` matched the class and quoted NOTHING.
        A classification with no evidence is a failure the operator cannot diagnose."""
        from holon.execution.failure import classify_log
        from tests.helpers import KernelCase
        import tempfile, pathlib
        with tempfile.TemporaryDirectory() as d:
            log = pathlib.Path(d) / "driver.log"
            log.write_text("$ bash dept/scripts/x.sh\n[cwd] /x\n[exit] 1\n"
                           "x.sh: line 12: HOME: unbound variable\n")
            cls, ev = classify_log(str(log))
        self.assertEqual("command_error", cls)
        self.assertIn("[exit] 1", ev,
                      "the evidence must quote the line that decided the class")


class HardeningWaveA(KernelCase):
    """The wave-A classifier fixes: a driver's own journal ledger is not a verdict, the
    gateway's `upstream_unavailable` is a provider fault, and a readable unmatched log
    settles."""

    def setUp(self):
        super().setUp()
        # The capability is driver-DECLARED (journal_ledger in its toml), never a kernel-side
        # name — bind one here so the ledger-prose tests exercise the mechanism, not the name.
        from types import SimpleNamespace
        failure.bind_drivers({"ledger-driver": SimpleNamespace(
            journal_ledger=True, tokens_cumulative=False)})
        self.addCleanup(failure.bind_drivers, None)

    def _log(self, text, name="driver.log"):
        run_dir = self.home.run_dir("run_probe")
        run_dir.mkdir(parents=True, exist_ok=True)
        path = run_dir / name
        path.write_text(text)
        return path

    def test_ledger_prose_cannot_decide_permission(self):
        """Measured live 2026-12-09: journal-ledger runs whose only `permission` match was a
        `<n>\t- <date> [success]` entry quoting an EACCES the body had already
        worked around — the run died of something else and was classed `permission`."""
        ledger = (
            "[trace] connection_phase=waiting for response\n"
            "  108\t- 2026-11-24 [success] Name an owner: the probe hit EACCES with a token, "
            "permission denied on the drafts dir, and the seat recorded it\n"
            "[trace] tool_exec_done name=mcp id=call-1\n"
            "Error: no run: pass run_id, or call from a run (HOLON_RUN_TOKEN)\n")
        log = self._log(ledger)
        cls, _ev = failure.classify_log(log, driver="ledger-driver")
        self.assertNotEqual(cls, "permission",
                            "a [success] ledger entry quoting EACCES is prose, not the cause")
        # and the SAME bytes under a driver with no journal still classify honestly
        cls2, _ = failure.classify_log(log)
        self.assertEqual(cls2, "permission",
                         "without the journal filter the quoted fault still reads as one")

    def test_ledger_lines_do_not_hide_a_real_verdict(self):
        """The filter removes journal lines only — a real driver-side permission fault
        outside the ledger still classifies."""
        log = self._log(
            "  108\t- 2026-11-24 [success] recorded an earlier EACCES probe\n"
            "sh: /dept/tool.sh: Permission denied\n")
        cls, ev = failure.classify_log(log, driver="ledger-driver")
        self.assertEqual(cls, "permission")
        self.assertIn("Permission denied", ev)
        self.assertNotIn("[success]", ev, "evidence must quote the verdict line, not the journal")

    def test_the_gateways_upstream_unavailable_is_a_provider_fault(self):
        """The largest live `unknown` bucket: `dsh: SERVER: 503 upstream_unavailable —
        all providers failed`. A provider outage is `provider_error`, and the
        efficiency guard now insulates upgrade verdicts from exactly this class."""
        log = self._log(
            "dsh: reasoning:\nLet me start by loading the required skills.\n\n"
            'dsh: SERVER: 503: {"type":"server_error","code":"upstream_unavailable",'
            '"message":"all providers failed; last was kilocode"}\n')
        cls, ev = failure.classify_log(log)
        self.assertEqual(cls, "provider_error", cls)
        self.assertIn("upstream_unavailable", ev)

    def test_a_readable_unmatched_log_is_a_settled_unknown(self):
        """`("unknown", "")` stored NULL evidence, which the classify sweep reads as
        'never looked at' and re-reads on EVERY heartbeat — the fixed point the sweep's
        own comments measured. A log that was read and matched nothing has been looked
        at; the evidence says so."""
        cls, ev = failure.classify_log(self._log("prose and more prose\nnothing known\n"))
        self.assertEqual(cls, "unknown")
        self.assertTrue(ev)


if __name__ == "__main__":
    unittest.main()
