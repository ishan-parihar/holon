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
    # instance fan-out rather than pretending it is a single schedule.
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

# Cron-ish cadence guesses for the missed_policy default: high-frequency probes skip
# missed windows; daily/weekly scans coalesce them into exactly one catch-up.
_COALESCE_CADENCE = re.compile(r"(daily|weekly|monthly|@daily|@weekly|@monthly|"
                               r"@hourly|hourly|0 0 |0 \*|Mon|Sun)", re.I)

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


def _missed_policy(cadence: str | None) -> str:
    """skip for high-frequency probes, coalesce_one for daily-or-slower scans."""
    if cadence and _COALESCE_CADENCE.search(cadence):
        return "coalesce_one"
    return "skip"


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
        parts = line.split(None, 5)
        if len(parts) < 6:
            continue
        cron, command = " ".join(parts[:5]), parts[5]
        if not _DOMAIN_RE.search(command):
            continue
        drafts.append({
            "source": "crontab",
            "cron": cron,
            "command": command,
            "missed_policy": _missed_policy(cron),
            "overlap_policy": "skip",
            "credential_preflight": _secret_names(command),
            "disposition": "ABSORB_AS_NATIVE_SCHEDULE",
            "note": "DRAFT ONLY — review command/env before `holon schedule add`",
        })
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
            disp = DISPOSITIONS.get(name, DISPOSITIONS.get(svc_name, "UNCLASSIFIED"))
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
                    "cron": cadence if cadence and re.match(r"^[\d*,/-]+(\s+[\d*,/-]+){4}", cadence) else None,
                    "command": exec_text or None,
                    "missed_policy": _missed_policy(cadence),
                    "overlap_policy": "skip",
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
