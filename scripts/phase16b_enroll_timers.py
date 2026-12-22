#!/usr/bin/env python3
"""Phase 16B enrollment helper — DRAFT GENERATOR ONLY. Never executes anything live.

The Phase 16A audit (`_audit/UNIFIED_SUPERVISOR_AND_AUTOMATION_REDTEAM.md`) classified
every external systemd timer/cron that runs venture or kernel code as
`ABSORB_AS_NATIVE_SCHEDULE`: deterministic script lane work that belongs inside the
unified scheduler, not in a hand-timer that bypasses the contract gate, telemetry,
cost ledger, immune incidents and log rotation.

This script reads the LIVE host's unit files and crontab (read-only) and emits, for
each enrollment candidate, a DRAFT:

  * a `schedules` row draft (kind/cron/command or script, missed_policy,
    overlap_policy) — the shape `holon schedule add`/`operation add` consumes;
  * a credential-preflight note (which env/secret NAMES the unit's ExecStart
    references — names only, never values);
  * the disposition the audit assigned (ABSORB_AS_NATIVE_SCHEDULE vs
    BRIDGE_EXTERNAL_SYSTEM vs RETIRE_DELETE).

It NEVER: enables/disables units, edits crontab, writes the kernel DB, or runs the
commands it drafts. Phase 16B applies these drafts by hand after the Chair confirms
scope — the same dry-run discipline `internalize`/`unadopt` already keep.

Usage:
    python3 scripts/phase16b_enroll_timers.py [--home ~/holon] [--json] [--unit-dir DIR]
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

# The audit's disposition table, verbatim. A unit not listed here is reported as
# UNCLASSIFIED — the helper refuses to guess a disposition the audit never made.
DISPOSITIONS = {
    # ABSORB_AS_NATIVE_SCHEDULE — deterministic script/agentic work the daemon's
    # scheduler should own directly.
    "trading-ops-pull.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    # Phase 24A: the five timers the first dry-run left UNCLASSIFIED. All are
    # deterministic script-lane work — the same class the audit absorbed above.
    "trading-ops-ledger-sync.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "career-metrics.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "lifeos-notion-backup.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "lifeos-refresh-snapshot.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "memory-wire-watchdog.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "inbox-scanner.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "resume-variant.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "resume-figures.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "daily-apply-digest.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "holon-liveness.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "holon-feed-bridge.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "loo-events-notify.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    "loo-snapshot-refresh.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    # loo-quote@ is a TEMPLATE unit — one instance per symbol; the draft notes the
    # instance fan-out rather than pretending it is a single schedule. Phase 24A:
    # instances (loo-quote@day-start/-end.timer) inherit this via the template
    # fallback in the lookup below — they were the last two UNCLASSIFIED timers.
    "loo-quote@.timer": "ABSORB_AS_NATIVE_SCHEDULE",
    # ABSORB_AS_SUPERVISED_CHILD — long-lived daemons now declared by service.toml.
    "holon-telegram-conversational.service": "ABSORB_AS_SUPERVISED_CHILD",
    "holon-telegram-dashboard.service": "ABSORB_AS_SUPERVISED_CHILD",
    # BRIDGE_EXTERNAL_SYSTEM — genuinely external/privileged; stays a unit, observed
    # passively by [watch_probe] external_units.
    "holon-runner.service": "BRIDGE_EXTERNAL_SYSTEM",
    # RETIRE_DELETE — dead duplicates the unified supervisor replaces.
    "holon-broker.service": "RETIRE_DELETE",
    "holon-tick.timer": "RETIRE_DELETE",
    "holon-tick.service": "RETIRE_DELETE",
    "holon-watchdog.timer": "RETIRE_DELETE",
    "holon-watchdog.service": "RETIRE_DELETE",
    "holon-instance-autocommit.timer": "RETIRE_DELETE",
    "holon-instance-autocommit.service": "RETIRE_DELETE",
    "holon-watch-probe.timer": "RETIRE_DELETE",
}

# Only units in the audit's domain are drafted — the helper must not turn every
# unrelated user timer on the host into a Holon enrollment candidate.
_DOMAIN_RE = re.compile(
    r"holon|loo|trading|resume|inbox|daily-apply|career|freelance|oss|design|"
    r"lifeos|opportunity|watch-probe|autocommit|skills-sync|memory-wire", re.I)

# Crontab entries that must NEVER enroll, matched on the command line: the
# pioneer-qf `@reboot` auto-resume is Plane-B venture runtime (law 10 — the two
# stacks share vocabulary and nothing else). Phase 24A: it used to draft as
# ABSORB_AS_NATIVE_SCHEDULE with a garbage "@reboot sleep 90 && cd" cron field.
_CRON_DISPOSITIONS = [
    (re.compile(r"pioneer-qf"), "BRIDGE_EXTERNAL_PLANE_B"),
]

# systemd calendar keywords -> cron (systemd `weekly` is MONDAY 00:00, not Sunday).
_KEYWORD_CRON = {
    "daily": "0 0 * * *",
    "hourly": "0 * * * *",
    "weekly": "0 0 * * 1",
    "monthly": "0 0 1 * *",
    "yearly": "0 0 1 1 *",
    "annually": "0 0 1 1 *",
    "quarterly": "0 0 1 1,4,7,10 *",
    "semiannually": "0 0 1 1,7 *",
    "minutely": "* * * * *",
}
_UNSUPPORTED_KEYWORDS = {"secondly"}
_WEEKDAY_NAMES = {"sun": 0, "mon": 1, "tue": 2, "wed": 3,
                  "thu": 4, "fri": 5, "sat": 6}
_TZ_TOKEN_RE = re.compile(r"^[A-Za-z]+(?:/[A-Za-z0-9_+-]+)*$")
_DATE_TOKEN_RE = re.compile(r"[0-9A-Za-z*?,./-]+")

# Cron-ish cadence guesses for the missed_policy default are gone: the policy is
# now derived from the TRANSLATED cron (`_missed_policy`), which cannot disagree
# with the schedule it describes.

_SECRET_NAME_RE = re.compile(
    r"\b[A-Z][A-Z0-9_]*(TOKEN|SECRET|PASSWORD|PASSWD|KEY|KEYS|CREDENTIALS?|API_KEY)\b")
_ENV_RE = re.compile(r"\$\{?([A-Z][A-Z0-9_]*)\}?")
_EXEC_RE = re.compile(r"^ExecStart=(.*)$", re.M)
_CAL_RE = re.compile(r"^OnCalendar=(.*)$", re.M)
_ACTIVE_SEC_RE = re.compile(r"^OnUnitActiveSec=(.*)$", re.M)


def _read_unit(path: Path) -> dict:
    out = {"exec": [], "calendar": [], "active_sec": [], "description": ""}
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return out
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("Description="):
            out["description"] = line.split("=", 1)[1]
        elif line.startswith("ExecStart="):
            out["exec"].append(line.split("=", 1)[1].strip())
        elif line.startswith("OnCalendar="):
            out["calendar"].append(line.split("=", 1)[1].strip())
        elif line.startswith("OnUnitActiveSec="):
            out["active_sec"].append(line.split("=", 1)[1].strip())
    return out


def _cadence_guess(unit: dict, timer_text: str) -> str | None:
    if unit["calendar"]:
        return unit["calendar"][0]
    if unit["active_sec"]:
        return f"every {unit['active_sec'][0]}"
    for line in timer_text.splitlines():
        if line.strip().startswith(("OnCalendar=", "OnUnitActiveSec=")):
            return line.split("=", 1)[1].strip()
    return None


def _field_value(tok: str, lo: int, hi: int, names: dict | None) -> int | None:
    tok = tok.strip()
    if names and tok.lower() in names:
        v = names[tok.lower()]
    else:
        try:
            v = int(tok)
        except ValueError:
            return None
    return v if lo <= v <= hi else None


def _expand_field(field: str, lo: int, hi: int, names: dict | None = None) -> str | None:
    """One systemd calendar component (`*`, `8`, `09,18`, `00/5`, `1-5/2`, `Mon..Fri`)
    -> the equivalent cron field text, or None when it has no cron equivalent."""
    field = field.strip()
    if not field:
        return None
    if field == "*":
        return "*"
    parts = []
    for tok in field.split(","):
        tok = tok.strip()
        if not tok:
            return None
        if "/" in tok:
            base, _, st = tok.partition("/")
            try:
                step = int(st)
            except ValueError:
                return None
            if step < 1:
                return None
        else:
            base, step = tok, 1
        if base == "*":
            parts.append(f"*/{step}" if step != 1 else "*")
            continue
        is_range = ".." in base or "-" in base
        if ".." in base:
            a_s, _, b_s = base.partition("..")
        elif "-" in base:
            a_s, _, b_s = base.partition("-")
        else:
            a_s = b_s = base
        a = _field_value(a_s, lo, hi, names)
        b = _field_value(b_s, lo, hi, names) if is_range else a
        if a is None or b is None or (is_range and a > b):
            return None
        if not is_range:
            # `a/n` in systemd means "a, a+n, ..." — cron spells it `a-hi/n`
            # (`*/n` when a is the field floor, the common `00/5` case).
            parts.append(str(a) if step == 1 else (f"*/{step}" if a == lo
                                                   else f"{a}-{hi}/{step}"))
        else:
            parts.append(f"{a}-{b}" + (f"/{step}" if step != 1 else ""))
    return ",".join(parts)


def oncalendar_to_cron(expr: str) -> tuple[str | None, str | None]:
    """systemd `OnCalendar=` value -> 5-field cron.

    Returns `(cron, None)` for a supported schedule or `(None, reason)` — the
    reason is reported on the draft, never a silent `cron: null`. Supported:
    the calendar keywords, `HH:MM[:SS]`, `*-*-* HH:MM[:SS]`, weekday + date +
    time in any order, `*`/lists/ranges/steps in every field, `..` ranges,
    trailing timezone suffixes, and second-precision `*:00`. Unsupported
    (flagged, not guessed): year-qualified dates, sub-minute components,
    wrapping weekday ranges, and `secondly`.
    """
    expr = expr.strip()
    if not expr:
        return None, "empty OnCalendar expression"
    low = expr.lower()
    if low in _KEYWORD_CRON:
        return _KEYWORD_CRON[low], None
    if low in _UNSUPPORTED_KEYWORDS:
        return None, f"'{expr}' fires every second — no cron equivalent"
    tokens = expr.split()
    # A trailing timezone name (UTC, IST, Europe/...) is not a calendar field.
    while len(tokens) > 1 and _TZ_TOKEN_RE.match(tokens[-1]) \
            and tokens[-1].lower() not in _WEEKDAY_NAMES \
            and tokens[-1].lower() not in _KEYWORD_CRON:
        tokens.pop()
    dow = date = tim = None
    for tok in tokens:
        if ":" in tok:
            if tim is not None:
                return None, f"multiple time fields in '{expr}'"
            tim = tok
        elif "-" in tok and _DATE_TOKEN_RE.fullmatch(tok):
            if date is not None:
                return None, f"multiple date fields in '{expr}'"
            date = tok
        elif re.search(r"[A-Za-z]", tok) or ".." in tok:
            if dow is not None:
                return None, f"multiple weekday fields in '{expr}'"
            dow = tok
        else:
            return None, f"unrecognized calendar field '{tok}' in '{expr}'"
    ymd = (date or "*-*-*").split("-")
    if len(ymd) != 3:
        return None, f"date field '{date}' is not YEAR-MONTH-DAY"
    year, month, dom = ymd
    if year != "*":
        return None, f"year-qualified schedule '{expr}' has no cron equivalent"
    if tim is None:
        hour, minute, second = "0", "0", "0"
    else:
        parts = tim.split(":")
        if not 2 <= len(parts) <= 3:
            return None, f"time field '{tim}' is not HH:MM[:SS]"
        hour, minute = parts[0], parts[1]
        second = parts[2] if len(parts) == 3 else "0"
    if set(second) != {"0"}:
        return None, f"sub-minute component '{second}' in '{expr}' has no cron equivalent"
    cron_min = _expand_field(minute, 0, 59)
    cron_hour = _expand_field(hour, 0, 23)
    cron_dom = _expand_field(dom, 1, 31)
    cron_month = _expand_field(month, 1, 12)
    cron_dow = _expand_field(dow or "*", 0, 6, names=_WEEKDAY_NAMES)
    expanded = [cron_min, cron_hour, cron_dom, cron_month, cron_dow]
    if any(v is None for v in expanded):
        return None, f"unsupported field in '{expr}'"
    return " ".join(expanded), None


def _missed_policy(cron: str | None) -> str:
    """skip for high-frequency probes, coalesce_one for daily-or-slower schedules.

    Judged on the TRANSLATED cron, not the source syntax: a fixed minute AND a
    fixed hour (no `*`, no step) means at most a handful of firings a day, so a
    missed window coalesces into exactly one catch-up. Stepped or wildcard
    minute/hour fields are probes — they skip."""
    if not cron:
        return "skip"
    fields = cron.split()
    if len(fields) != 5:
        return "skip"
    minute, hour = fields[0], fields[1]
    if minute == "*" or hour == "*" or "/" in minute or "/" in hour:
        return "skip"
    return "coalesce_one"


def _secret_names(*texts: str) -> list[str]:
    """Env-var NAMES the ExecStart references — names only, never values (the
    preflight is 'which credentials must exist', not 'what they are')."""
    found = set()
    for t in texts:
        found.update(_SECRET_NAME_RE.findall(t))
        found.update(_ENV_RE.findall(t))
    # `_ENV_RE` catches every $VAR; keep only secret-shaped ones for the preflight
    # note, plus anything already flagged — a plain $HOME is not a credential.
    return sorted(n for n in found if _SECRET_NAME_RE.fullmatch(n)
                  or re.search(r"(TOKEN|SECRET|PASSWORD|KEY|CREDENTIAL)", n))


# crontab `@keyword` schedules -> cron where one exists (@reboot has none: it
# fires once at boot, not on a calendar).
_CRON_KEYWORD_MAP = {
    "@yearly": "0 0 1 1 *", "@annually": "0 0 1 1 *",
    "@monthly": "0 0 1 * *", "@weekly": "0 0 * * 1",
    "@daily": "0 0 * * *", "@midnight": "0 0 * * *",
    "@hourly": "0 * * * *",
}


def _cron_drafts() -> list[dict]:
    """Live `crontab -l` lines as draft schedules — read-only, never installed."""
    import subprocess
    drafts = []
    try:
        r = subprocess.run(["crontab", "-l"], capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return drafts
    if r.returncode != 0:
        return drafts
    for raw in r.stdout.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        unsupported = None
        if line.startswith("@"):
            # `@reboot cmd...` used to parse as cron="@reboot sleep 90 && cd" —
            # five garbage fields sliced off the front of the command.
            head, _, command = line.partition(" ")
            sched = head.lower()
            command = command.strip()
            cron = _CRON_KEYWORD_MAP.get(sched)
            if cron is None:
                unsupported = (f"'{sched}' is not a recurring calendar schedule"
                               if sched != "@reboot" else
                               "'@reboot' fires once at boot — no recurring schedule")
        else:
            parts = line.split(None, 5)
            if len(parts) < 6:
                continue
            sched = " ".join(parts[:5])
            command = parts[5]
            cron = sched
        if not _DOMAIN_RE.search(command):
            continue
        disp = next((d for rx, d in _CRON_DISPOSITIONS if rx.search(command)),
                    "ABSORB_AS_NATIVE_SCHEDULE")
        draft = {
            "source": "crontab",
            "cron": cron,
            "command": command,
            "missed_policy": _missed_policy(cron),
            "overlap_policy": "skip",
            "credential_preflight": _secret_names(command),
            "disposition": disp,
            "note": "DRAFT ONLY — review command/env before `holon schedule add`",
        }
        if unsupported:
            draft["unsupported"] = unsupported
        if disp != "ABSORB_AS_NATIVE_SCHEDULE":
            draft["note"] = (f"{disp} — external plane, never enroll in the "
                             "A-side scheduler")
        drafts.append(draft)
    return drafts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--home", default=os.environ.get("HOLON_HOME") or str(Path.home() / "holon"))
    ap.add_argument("--unit-dir",
                    default=os.environ.get("HOLON_SYSTEMD_USER_DIR")
                    or str(Path.home() / ".config" / "systemd" / "user"),
                    help="systemd --user unit directory to scan (read-only)")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    args = ap.parse_args(argv)

    unit_dir = Path(args.unit_dir)
    drafts: list[dict] = []
    if unit_dir.is_dir():
        for timer in sorted(unit_dir.glob("*.timer")):
            if not _DOMAIN_RE.search(timer.name):
                continue
            svc_name = timer.name[:-6] + ".service"   # .timer → .service
            unit = _read_unit(timer)
            svc_path = unit_dir / svc_name
            svc = _read_unit(svc_path)
            exec_text = " ".join(svc["exec"] or unit["exec"])
            cadence = _cadence_guess(unit, timer.read_text(errors="replace")
                                     if timer.is_file() else "")
            name = timer.name
            disp = DISPOSITIONS.get(name) or DISPOSITIONS.get(svc_name)
            if disp is None and "@" in name:
                # template instance (loo-quote@day-start.timer) inherits the
                # template's disposition (loo-quote@.timer)
                disp = DISPOSITIONS.get(name.split("@", 1)[0] + "@.timer")
            disp = disp or "UNCLASSIFIED"
            # The schedule draft carries a REAL cron whenever the OnCalendar
            # expression translates; when it cannot, `unsupported` names why —
            # never a silent `cron: null`.
            cron_val, cron_err, extra_crons = None, None, []
            if unit["calendar"]:
                cron_val, cron_err = oncalendar_to_cron(unit["calendar"][0])
                for extra_cal in unit["calendar"][1:]:
                    c, _e = oncalendar_to_cron(extra_cal)
                    extra_crons.append(c or extra_cal)
            elif unit["active_sec"]:
                cron_err = (f"interval timer (OnUnitActiveSec="
                            f"{unit['active_sec'][0]}) — no wall-clock cron equivalent")
            else:
                cron_err = "no OnCalendar schedule found"
            drafts.append({
                "source": "systemd-user",
                "unit": name,
                "service_unit": svc_name if svc_path.is_file() else None,
                "description": unit["description"] or svc["description"],
                "cadence": cadence,
                "exec": exec_text or None,
                "disposition": disp,
                "schedule_draft": ({
                    "kind": "command",
                    "cron": cron_val,
                    "command": exec_text or None,
                    "missed_policy": _missed_policy(cron_val),
                    "overlap_policy": "skip",
                    **({"unsupported": cron_err} if cron_err else {}),
                    **({"extra_crons": extra_crons} if extra_crons else {}),
                } if disp == "ABSORB_AS_NATIVE_SCHEDULE" else None),
                "credential_preflight": _secret_names(exec_text,
                                                      timer.read_text(errors="replace")
                                                      if timer.is_file() else ""),
                "note": "DRAFT ONLY — Phase 16B applies after Chair confirms scope",
            })
        # .service files with no .timer (long-running or path/timer-less units)
        for svc_file in sorted(unit_dir.glob("*.service")):
            if not _DOMAIN_RE.search(svc_file.name):
                continue
            if svc_file.name in {d["service_unit"] for d in drafts} or \
                    svc_file.name.replace(".service", ".timer") in {d["unit"] for d in drafts}:
                continue
            name = svc_file.name
            disp = DISPOSITIONS.get(name, "UNCLASSIFIED")
            if disp == "UNCLASSIFIED":
                continue
            svc = _read_unit(svc_file)
            exec_text = " ".join(svc["exec"])
            drafts.append({
                "source": "systemd-user",
                "unit": name,
                "service_unit": name,
                "description": svc["description"],
                "cadence": None,
                "exec": exec_text or None,
                "disposition": disp,
                "schedule_draft": None,
                "credential_preflight": _secret_names(exec_text),
                "note": "DRAFT ONLY — long-lived units become service.toml manifests "
                        "(ABSORB_AS_SUPERVISED_CHILD) or retire (RETIRE_DELETE)",
            })
    drafts.extend(_cron_drafts())

    out = {
        "phase": "16B-enrollment-drafts",
        "dry_run": True,
        "home": args.home,
        "unit_dir": str(unit_dir),
        "disclaimer": "DRAFTS ONLY — nothing was enabled, disabled, installed, or executed",
        "drafts": drafts,
    }
    if args.json:
        print(json.dumps(out, indent=2, default=str))
    else:
        print(f"phase16b enrollment drafts (DRY RUN — nothing executed)")
        print(f"  unit_dir={unit_dir}  home={args.home}")
        counts: dict[str, int] = {}
        for d in drafts:
            counts[d["disposition"]] = counts.get(d["disposition"], 0) + 1
            sched = " +schedule-draft" if d.get("schedule_draft") else ""
            creds = f" creds={','.join(d['credential_preflight'])}" if d["credential_preflight"] else ""
            print(f"  [{d['disposition']:<28}] {d.get('unit') or '(crontab)'}"
                  f"{sched}{creds}")
        print("  totals: " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
