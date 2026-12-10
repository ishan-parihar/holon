"""Why a run failed, read from the harness's own log.

The kernel knew a run failed and nothing else. Every reader — the Chair in the Command Center, an
agent with the native tools, the incident the kernel opens for a stage that keeps failing — had to
open the log and read it. The 2026-11-06 terrain audit did exactly that for 362 failed and timed
out runs and found four causes behind 341 failures: 263 permission faults, 40 route timeouts, 23
missing libraries and a handful of configuration and deadline cases. Four causes, one reading, no
one else able to see them.

So the kernel reads its own run's log once, when the run ends, and writes what it says on the run
row. The rule is deterministic and local: a signature in the log, a class from
`holon.core.vocab.FAILURE_CLASSES`. No model call, no second rule in the browser, and the same
answer for every reader.

The classes name the MECHANISM, never the product that produced it: the kernel may not name a
harness (law 2), and a class that named one would be a class the next harness could not use.
"""

from pathlib import Path
import os
import re

from holon.core import vocab

# The evidence a run carries when there was no log to read. It is the ABSENCE of a look rather than
# the result of one, so a reader deciding whether a row is settled must not read it as a finding --
# `Work.classify_failures` selects on exactly that distinction. Named here because the sweep and the
# classifier are in different modules and neither can see the other's literal.
NO_LOG_EVIDENCE = "no log was recorded for this run"

# A signature in the log, and the class it means. First match wins, so the order is the order of
# specificity: a route that timed out is a route that timed out even if the log also mentions a
# path it could not read on the way out.
_PATTERNS = (
    # THE RESULT LANDED AND THE DRIVER SAID SO -- FIRST, BECAUSE IT IS THE ONE SIGNAL THAT SPEAKS
    # ABOUT THE RUN'S FATE RATHER THAN ABOUT SOMETHING THE LOG MENTIONS.
    #
    # Measured live 2026-11-22: four runs failed with no class, whose logs end with the harness
    # reporting that the run's result was already in -- the agent submitted, the driver stopped, and
    # the run was written `failed`. A silent failure that is not a failure: it is a success the
    # kernel recorded as a failure, and until it had a class it sat in the unexplained bucket where
    # nobody could count it.
    #
    # WHY IT MOVED TO THE FRONT (round 83). Measured live 2026-11-23: 18 of the 124 failed runs whose
    # log says the result landed were classed `permission` instead. Every occurrence of "permission
    # denied" in those logs is the AGENT'S OWN PROSE -- quoting a memory record, or reasoning about
    # whether a refusal it had already worked around was real. One plan run says it outright: "an
    # ACL/seat denial, not a mode denial", and re-ran the probe as separate calls, recorded the
    # refusal, and submitted. The classifier read the phrase as the cause of death and named a
    # permission fault that never happened.
    #
    # The order was documented as "the order of specificity". This is the most specific statement a
    # log can make: the DRIVER, not the body, is saying the result was already in. A phrase the
    # agent wrote about a refusal is not evidence about why the run ended -- the agent writes prose,
    # and prose quotes.
    ("result_landed", re.compile(
        r"result was already in|flush on a closed handle", re.I)),
    # THE PROVIDER REFUSED THE ROUTE AS THROTTLED. Measured live 2026-11-23: two design-aesthetics
    # runs (gates work:tsk_01M84AZERX8Z77HQW071TY2QXG and work:tsk_01M84823BSR75RPH2BAEPE6YQ3) ended
    # with the driver's own terminal line `dsh: RATE_LIMIT: 429 ... chain_throttled ... every provider
    # in the chain is throttled`, and BOTH were classed `command_error` -- because an inner bash probe
    # the agent had run printed `[exit] 1`, and the command_error regex matches any `[exit] N` line in
    # the log, not only the run's own. A transient throttle was recorded as a work defect and gated
    # the work at efficacy with ZERO retries.
    #
    # ANCHORED ON THE DRIVER'S PREFIX, for the reason the result_landed note above gives: the agent
    # writes prose and prose quotes. A body that merely mentions a 429 it worked around is not a run
    # that died of one; `dsh: RATE_LIMIT` is the driver speaking about the run's fate.
    ("rate_limit", re.compile(
        r"dsh:\s*RATE_LIMIT|rate_limit_error|chain_throttled"
        r"|rate_limit_exceeded|too many requests|HTTP\s*429|status[_ ]?code[\"':= ]+429", re.I)),
    # THE PROVIDER ERRORED MID-STREAM. Measured live 2026-12-09: 16 runs ended with the driver's
    # own terminal line `dsh: PI_AI_ERROR: the request failed after the response had started` and
    # ALL classified `unknown` — a transient provider fault sitting in the unexplained bucket,
    # indistinguishable from a harness that said nothing. Anchored on the error token itself
    # (the mechanism's name, not the product's): `PI_AI_ERROR` is the signature the route emits
    # when the stream dies after headers, and "after the response had started" is the part that
    # makes it transient rather than a config fault.
    ("provider_error", re.compile(
        r"PI_AI_ERROR|after the response had started"
        # THE GATEWAY'S OWN TERMINAL VERDICT. Measured live 2026-12-09: the largest single
        # `unknown` bucket on the estate — the driver's terminal line
        # `dsh: SERVER: 503: {"type":"server_error","code":"upstream_unavailable",
        # "message":"all providers failed; last was kilocode"}` matched nothing, so a
        # provider-side outage sat in the unexplained bucket indistinguishable from a
        # harness that said nothing. `upstream_unavailable` / `all providers failed` are
        # the mechanism's words, not the product's.
        r"|upstream_unavailable|all providers failed", re.I)),
    # The route answered late or not at all. Measured: 35 runs carrying the gateway's own
    # "HTTP 504 ... upstream_timeout" and 5 carrying the harness's loop ceiling ("request timed out
    # after Ns (loop request_timeout ceiling)"). The gateway's deadline is the gateway's.
    ("route_timeout", re.compile(
        r"upstream_timeout|HTTP\s*50[234]|produced no response within|request timed out", re.I)),
    # The process was refused a path it needed. Measured: 230 runs whose log ends
    # "Operation not permitted (os error 1)" (the harness could not open its own state under the
    # agent user's reach), 30 whose shell says "Permission denied" (the binary was not executable
    # for that user) and 3 carrying EACCES. One class, because one fix covers all three: the
    # trust boundary's grants, not the harness.
    ("permission", re.compile(
        r"permission denied|operation not permitted|EACCES|EPERM", re.I)),
    # A library the harness needs is not installed. Measured: 23 runs dying at the loader with
    # "error while loading shared libraries". The harness's own packaging, not the kernel's.
    # A library the harness needs is not installed. Measured: 23 runs dying at the loader with
    # "error while loading shared libraries". The harness's own packaging, not the kernel's.
    #
    # AND THE KERNEL'S OWN REFUSAL, which is the same shape: the command does not resolve on this
    # machine, so nothing ran. Measured 2026-11-24: 13 failed runs whose entire 222-byte log was
    # "REFUSED: its command does not resolve on this machine" read as unclassifiable, because the
    # classifier did not know the kernel's own words. The kernel wrote that evidence itself.
    ("missing_dependency", re.compile(
        r"error while loading shared libraries|cannot open shared object file"
        r"|REFUSED: its command does not resolve", re.I)),
    # The harness's own configuration did not parse. Measured: 2 runs refusing to start on an
    # invalid TOML file.
    ("invalid_configuration", re.compile(
        r"invalid TOML|configuration error|failed to parse", re.I)),
    # The seat refused the harness's calls: the policy names a command vocabulary and the harness
    # asked for something else, so every native call was refused. Measured on the 2026-11-06
    # corpus as the refusals file beside the log (33 runs carry one) and in 5 logs directly.
    ("tools_refused", re.compile(
        r"neither an allow entry nor a standing grant|lockdown", re.I)),
    # A COMMAND THE KERNEL RAN EXITED NON-ZERO. `_close_run` sets this from the exit code it holds,
    # but a run that ended before that rule existed has no class and the SWEEP had no way to reach
    # it: every other pattern here models a harness, and a script lane has no harness. Measured
    # live 2026-11-22: 207 failed runs whose log is present, short, and ends with the kernel's own
    # `[exit] N` line and a shell diagnostic -- e.g. `company-kb-regrade.sh: line 12: HOME:
    # unbound variable` -- classified `unknown` forever, which earns an agent's retries for what is
    # a deterministic script failure.
    # 124 is the SHELL's own "timed out after Ns" exit, and 125/126 are its own invocation
    # failures: those are the deadline arm's, and stealing them here would classify a timed-out
    # BODY as a broken command, which sends the operator to a different half of the codebase.
    # ANCHORED IN THE HEADER, and the code range is bounded. Two defects, both measured live
    # 2026-11-25: (a) the pattern matched ANY `[exit] N` line, so an inner bash probe the body ran
    # marked the whole run -- 415 driver logs carry that shape against 110 real timeouts, and 33 of
    # 71 gated gates rode on it; (b) `[1-9]` matched the FIRST DIGIT of 143, 137 and 139, so a
    # signal death was read as a command fault. The driver writes the run's exit on the line after
    # `[cwd]`, in the header -- a position, not a guess, and the same line `dream.py:110` reads.
    # 1..127 is the command-fault range: 124/125/126 are the shell's own timeouts and 128+ is a
    # signal death, neither of which is the command's fault.
    # BOTH HALVES OF THE FIX, IN ONE PATTERN, AND THAT IS THE WHOLE DEFECT. `_PATTERNS` listed
    # `command_error` twice and each copy carried ONE half:
    #
    #     the copy that RAN:  the `[cwd]` anchor MISSING,  exit range bounded `(?!0|12[4-6]|1[2-9][0-9])`
    #     the copy that did not: the `[cwd]` anchor PRESENT, exit range `(?!124|125|126)` ONLY
    #
    # `classify_log` returns on the first match, so the second copy was unreachable and the anchor
    # never applied -- while the survivor's own comment already claimed the anchor was there. The
    # survivor was ALSO wrong the other way: its range excluded only 124/125/126, so a SIGNAL
    # death (128+) read as a command fault, which the comment two lines above says it must not.
    # MERGED: the anchor (defect (a) -- a body's own inner bash probe printing `[exit] 1` cannot
    # mark the run) AND the bounded range (defect (b) -- a signal death is not a command fault).
    ("command_error", re.compile(
        r"^\[cwd\] [^\n]*\n\[exit\][ \t]+"
        r"(?!0|12[4-6]|1[2-9][0-9])(?:[1-9]|[1-9][0-9]|1[01][0-9]|12[0-7])[ \t]*$", re.M)),
)

# The driver's own sections. A harness that was stopped at its deadline says so in stderr; whether
# it spoke before that is the difference between "it never started working" and "it worked and did
# not finish", which are different repairs.
_DEADLINE = re.compile(r"timed out after|driver timed out", re.I)
_STDOUT = re.compile(r"--- stdout ---\n(.*?)(?:\n--- stderr ---|\Z)", re.S)


def _evidence(lines: list[str], pattern: re.Pattern) -> str:
    """The one line that decided the class: the last line carrying the deciding signature.

    The deciding signature, and not "the last line that looks like a problem": a run whose log
    holds both a permission fault and a refused tool call must quote the fault that decided its
    class, or the operator reads the evidence and fixes the wrong thing.

    A PATTERN THAT SPANS LINES IS MATCHED AGAINST THE WHOLE TEXT. `command_error`'s signature is
    the driver's own `[cwd]` header followed by its `[exit]` line -- two lines -- and searching each
    line separately can never match it, so the evidence came back EMPTY for every run the anchored
    pattern classified. That is why the anchored pattern sat in the file as an unused second copy:
    it could not have been landed without this, and the author left it rather than change the
    helper. The whole-text pass runs only when the line-by-line pass found nothing, so the common
    case is unchanged.
    """
    for line in reversed(lines):
        if pattern.search(line):
            return line.strip()[:240]
    # `\n` in a PATTERN SOURCE is the two characters backslash+n, not a newline, so the test is for
    # that escape and not for the character -- the first version of this check looked for the
    # character, which is never present, so the whole-text branch never ran.
    if len(lines) > 1 and "\\n" in getattr(pattern, "pattern", ""):
        joined = "\n".join(lines)
        m = pattern.search(joined)
        if m:
            return m.group(0).strip().splitlines()[-1][:240]
    return ""


# How much of the log to read. Measured on the 2026-11-06 corpus: the largest log is 453 KB, so a
# 1 MB tail covers every one of them whole — the signature is not always at the end (a run whose
# stdout ends in a long stream of output can hold its error 20 KB above its last byte), and a
# window that misses it decides "unknown" when the log says exactly what happened.
TAIL_BYTES = 1_000_000


def _read_tail(path: Path, limit: int = TAIL_BYTES) -> str:
    """The last `limit` bytes, without reading a whole multi-gigabyte log into memory."""
    with open(path, "rb") as fh:
        fh.seek(0, os.SEEK_END)
        size = fh.tell()
        fh.seek(max(0, size - limit))
        return fh.read(limit).decode("utf-8", errors="replace")


# A session journal's own record lines — `<n>\t- <date> [<tag>] <prose>` — are the body's
# QUOTED LEDGER, not the driver's verdict: the prose inside them quotes whatever the body
# read, including "EACCES" and "permission denied" it worked around. Measured live
# 2026-12-09: runs whose only `permission` match was a `[success]` ledger entry
# recording that an earlier probe had been refused — the run itself ended on an unrelated
# cause, and the classifier named a permission fault that never decided anything.
#
# WHICH drivers embed such a journal is a DRIVER-DECLARED capability (`journal_ledger`
# in its toml), never a kernel-side name check — law 2. The registry below is populated
# from `drivers.available(home)`; `bind_drivers` is the explicit/test seam.
_LEDGER_LINE = re.compile(r"^\s*\d+\t- \d{4}-\d{2}-\d{2} \[\w+\]")

_EXPLICIT: dict | None = None      # `bind_drivers` map, wins over every resolved home
_FLAG_HOME = None
_FLAGS_CACHE: dict = {}            # home root -> {driver: {capability: bool}}


def bind_home(home) -> None:
    """Point the capability lookup at an instance's drivers dir (called by `Kernel`)."""
    global _FLAG_HOME
    _FLAG_HOME = home


def bind_drivers(drivers_map) -> None:
    """Register `{name: driver}` capabilities directly — the test/explicit seam.
    `bind_drivers(None)` releases the binding and returns to per-home resolution."""
    global _EXPLICIT
    _EXPLICIT = (None if drivers_map is None else
                 {name: {"journal_ledger": bool(getattr(d, "journal_ledger", False)),
                         "tokens_cumulative": bool(getattr(d, "tokens_cumulative", False))}
                  for name, d in drivers_map.items()})


def _flags_for(home) -> dict:
    """{driver: capabilities} for one home, resolved once and cached per home root —
    two kernels on different instances in one process never read each other's drivers."""
    key = str(getattr(home, "root", home))
    if key not in _FLAGS_CACHE:
        flags = {}
        if home is not None:
            try:
                from holon.execution import drivers
                for name, d in drivers.available(home).items():
                    flags[name] = {"journal_ledger": bool(getattr(d, "journal_ledger", False)),
                                   "tokens_cumulative": bool(getattr(d, "tokens_cumulative", False))}
            except Exception:
                pass    # an unreadable driver registry must not break classification
        _FLAGS_CACHE[key] = flags
    return _FLAGS_CACHE[key]


def _flags() -> dict:
    if _EXPLICIT is not None:
        return _EXPLICIT
    return _flags_for(_FLAG_HOME) if _FLAG_HOME is not None else {}


def driver_flag(driver: str | None, key: str) -> bool:
    """A driver-declared capability (`journal_ledger`, `tokens_cumulative`), or False."""
    return bool((_flags().get(driver or "") or {}).get(key))


def token_blind_drivers(home=None) -> set:
    """Driver names whose `tokens_*` are session-cumulative, not per-run.

    The bound home's registry answers first; an explicit `home` is scanned too, and
    `bind_drivers` names union in — so a caller holding only a `Home` and a test holding
    only a binding both get the same answer.
    """
    names = {n for n, f in _flags().items() if f.get("tokens_cumulative")}
    h = home if home is not None else _FLAG_HOME
    if h is not None and h is not _FLAG_HOME:
        names |= {n for n, f in _flags_for(h).items() if f.get("tokens_cumulative")}
    return names


def _match_lines(lines: list[str], driver: str | None) -> list[str]:
    """The lines a pattern may decide on. For a driver whose log embeds the body's own
    journal, those record lines are prose — the same class of quote the ordering rules
    above already distrust."""
    if driver_flag(driver, "journal_ledger"):
        return [ln for ln in lines if not _LEDGER_LINE.match(ln)]
    return lines


def classify_log(log_path: str | Path | None, *, driver: str | None = None) -> tuple[str, str]:
    """The class and the evidence for one run's log.

    Returns `("unknown", "")` when the log cannot be read or does not say. A log the kernel cannot
    open is no answer, not a failure of the classifier: the run still failed, and the operator
    still has the log to read.
    """
    if not log_path:
        # NO PATH IS NOT THE SAME AS NO ANSWER. A run that died before `set_run_paths` has no log
        # and -- measured 2026-11-24, 13 such runs on the live estate -- no `stdout_tail` column to
        # fall back on, so this returned ("unknown", "") and was indistinguishable from a log that
        # exists and matches no pattern. The branch below already separates a missing FILE from a
        # log that says nothing; the absent PATH now says so too.
        return ("unknown", NO_LOG_EVIDENCE)
    path = Path(log_path)
    try:
        text = _read_tail(path)
    except OSError:
        # The log is not there: the run directory was collected, or the harness never wrote one.
        # That is not the same as a log that says nothing, and the operator has to be able to tell
        # the two apart — one is diagnosable, the other is gone.
        return ("unknown", "the log is not there")
    # The tail is enough: the driver's own summary is at the end, and a 300 MB transcript is not
    # worth reading to find out that it ended the same way.
    tail = text[-TAIL_BYTES:]
    lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]

    # AN EMPTY FILE IS A FINDING, NOT AN ABSENCE OF ONE. `classify_log` returned ("unknown", "") for
    # a log with zero bytes, which is the same answer it returns for a log that exists and says
    # something none of the patterns match. Those are different states with different repairs: a
    # log that says nothing is a harness that wrote and then hit something unwritten; a log that is
    # EMPTY is a driver that never produced a single line, and the reporter sits elsewhere -- the
    # run was closed before anything was written, or the child died before its first write.
    #
    # MEASURED LIVE 2026-11-24: `run_01M85ZEDCJPDMZD1KEXGY99FE9` failed with `exit_code IS NULL`,
    # a zero-byte driver.log and class `unknown`, so a run nothing wrote was classified the same as
    # a run that wrote something unexplained. `no_output` is the honest class and it already exists
    # in the vocabulary, so this changes which word is written, not what a reader has to know.
    if not lines:
        return ("no_output", "the driver log is empty: the harness wrote nothing at all")

    # The refusals file sits beside the log: a harness whose every call was refused writes it
    # there and says nothing about it in stdout.
    refusals = path.parent / "refusals.jsonl"
    try:
        if refusals.exists():
            tail += "\n" + refusals.read_text(errors="replace")[-4000:]
            lines += [ln.strip() for ln in tail.splitlines() if ln.strip()]
    except OSError:
        pass

    # THE DRIVER'S VERDICT LINES, NOT THE BODY'S JOURNAL. For a driver whose log embeds the
    # body's own session records, those lines are filtered out of BOTH the match text and the
    # evidence pool — a `[success]` ledger entry quoting "EACCES" is a record of something the
    # body saw, never the reason the run ended. The match text keeps the RAW lines (blank
    # lines included): `_STDOUT` finds its section boundary on the blank line between the
    # stdout and stderr markers, and a stripped join would weld the sections together.
    match_lines = _match_lines(lines, driver)
    journal = driver_flag(driver, "journal_ledger")
    match_text = "\n".join(
        ln for ln in tail.splitlines()
        if not journal or not _LEDGER_LINE.match(ln))
    for cls, pattern in _PATTERNS:
        if pattern.search(match_text):
            return (_known(cls), _evidence(match_lines, pattern))
    if _DEADLINE.search(match_text):
        if "--- stdout ---" in match_text:
            m = _STDOUT.search(match_text)
            spoke = bool(m and m.group(1).strip())
        elif "--- stderr ---" in match_text:
            # The stdout section starts before the window this read covers, so it was longer than
            # the window: the harness spoke, and was stopped at its deadline anyway. Measured on
            # the 2026-11-06 corpus: a 453 KB log whose stdout section ends 8 KB from the end.
            spoke = True
        else:
            return ("unknown", "the log mentions a deadline but carries no output sections")
        return (_known("deadline" if spoke else "no_output"),
                _evidence(match_lines, _DEADLINE) or "stopped at its deadline")
    # A READABLE LOG THAT SAYS NOTHING KNOWN IS A SETTLED ANSWER, AND THE EVIDENCE SAYS SO.
    # Returning "" here stored NULL evidence, which the sweep reads as "never looked at" and
    # re-classified on every heartbeat forever — measured live, hundreds of `unknown` rows
    # re-read each tick. The distinction the sweep needs is LOOKED-AT vs NOT-LOOKED-AT, and a
    # log that was read and matched nothing has been looked at.
    return ("unknown", "the log was read and matches no known failure signature")


def _known(cls: str) -> str:
    """A class outside the vocabulary is not a class: the kernel writes what `vocab` carries."""
    return cls if cls in vocab.FAILURE_CLASSES else "unknown"


# ── the pre-GC failure digest ────────────────────────────────────────────────
# `gc` collects the run directory of closed work, and with it the only copy of WHY the run
# failed: the class survives on the row, the log does not. `run_digest` is the bounded record
# written while the log still exists — at `_close_run`, and again by `gc.apply` as a backstop
# for runs closed before the column existed. It is a POINTER plus a tail, never a transcript:
# the class and evidence columns already carry the verdict, this carries enough of the log's
# own words for a reader to check it after the directory is gone.
_DIGEST_TAIL = 1500
_DIGEST_MAX = 6000


def run_digest(log_path: str | Path | None, *, exit_code: int | None = None,
               stage: str | None = None, driver: str | None = None,
               lane: str | None = None, ended_at: str | None = None,
               failure_class: str | None = None, failure_evidence: str | None = None) -> dict:
    """The structured failure record persisted on `runs.failure_digest` before GC.

    Reads the log tail once (bounded), keeps the LAST `_DIGEST_TAIL` chars of it verbatim, and
    derives the signal from the exit code the way a shell does: 128+n is signal n. A missing or
    unreadable log still yields a digest — the absence is itself the finding (`log_tail` empty,
    `log_present` false) rather than a reason to write nothing.
    """
    import json as _json
    out: dict = {"exit_code": exit_code, "signal": None, "stage": stage, "driver": driver,
                 "lane": lane, "ended_at": ended_at, "failure_class": failure_class,
                 "failure_evidence": (failure_evidence or "")[:500] or None,
                 "log_present": False, "log_tail": ""}
    if isinstance(exit_code, int) and exit_code >= 128:
        out["signal"] = exit_code - 128
    if log_path:
        try:
            text = _read_tail(Path(log_path))
            out["log_present"] = True
            out["log_tail"] = text[-_DIGEST_TAIL:]
        except OSError:
            pass
    # The whole document is capped: a digest that approaches a transcript stops being one, and
    # the column is read on every `run show`.
    blob = _json.dumps(out, ensure_ascii=False)
    if len(blob) > _DIGEST_MAX:
        out["log_tail"] = out["log_tail"][: max(0, _DIGEST_TAIL - (len(blob) - _DIGEST_MAX))]
    return out
