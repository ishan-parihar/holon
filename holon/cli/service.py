"""`holon service`: the declarative child-service registry's operator surface (Phase 16A).

Every long-lived child `holon.service` supervises is declared by a `service.toml`
manifest — `adapters/*/service*.toml` in the distribution, overridden per-instance by
`$HOLON_HOME/config/services.toml`. This module is the read/act door over that
registry plus the daemon's live `state.json` snapshot:

    holon service list                 every discovered manifest + live state
    holon service status [id]          one service's detail (or all)
    holon service restart <id>         drop a restart-request file the daemon's next
                                       poll honours (SIGTERM→SIGKILL→respawn, breaker
                                       reset) — works across restart_policy because it
                                       is an operator act, not an automatic one
    holon service enable|disable <id>  write `enabled` into config/services.toml —
                                       takes effect on the daemon's next discovery
    holon service gc-stale [--apply]   flag adopted_automations rows whose host unit
                                       or crontab line no longer exists (dry-run
                                       unless --apply; never deletes — `unadopt` is
                                       still the deliberate door)

Mutating verbs are `chair`-only; `list`/`status` are `any`/read-only. `holon/` names
no adapter: every row comes from the manifests.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from holon.cli._core import arg, command, _out


def _live_services(home: Path) -> dict[str, Any]:
    """The daemon's last `state.json` `services` snapshot — empty when no supervisor
    has run (a stopped daemon is reported as such, not as an error)."""
    try:
        from holon.execution import runtime_log
        state = runtime_log.read_state(home) or {}
    except Exception:
        return {}
    svcs = state.get("services")
    return svcs if isinstance(svcs, dict) else {}


def _merge_rows(home: Path) -> dict[str, Any]:
    """Manifest rows joined with live state — one row per discovered service id."""
    from holon.planes.registry import services as svc
    found = svc.status_rows(home)
    live = _live_services(home)
    rows = []
    for r in found["services"]:
        row = dict(r)
        row["live"] = live.get(r["id"])
        rows.append(row)
    # A live child with no manifest (hand-wired legacy child, e.g. broker) still shows.
    seen = {r["id"] for r in rows}
    for sid, st in sorted(live.items()):
        if sid not in seen:
            rows.append({"id": sid, "enabled": None, "argv": None,
                         "restart_policy": st.get("restart_policy"),
                         "readiness": None, "order": st.get("order"),
                         "source": "(supervisor)", "live": st})
    return {"services": rows, "errors": found["errors"],
            "daemon_state": "live" if live else "no supervisor state yet"}


def _emit(args, payload: dict, lines: list[str]) -> int:
    _out(args, payload, "\n".join(lines))
    return 0


@command(
    "service list",
    "any",
    "list every discovered service.toml child + its live supervised state (read-only)",
    mutates=False, readonly=True,
)
def cmd_service_list(args, k):
    data = _merge_rows(Path(k.home.root))
    lines = [f"{len(data['services'])} service(s) — daemon: {data['daemon_state']}"]
    for r in data["services"]:
        live = r.get("live") or {}
        state = ("alive" if live.get("alive") else
                 "broken" if live.get("broken") else
                 "stopped" if live else "-")
        lines.append(f"  {r['id']:<22} {state:<8} enabled={r['enabled']} "
                     f"policy={r.get('restart_policy') or '-'} "
                     f"readiness={r.get('readiness') or '-'} src={r.get('source')}")
    for e in data["errors"]:
        lines.append(f"  [manifest error] {e}")
    return _emit(args, data, lines)


@command(
    "service status",
    "any",
    "one service's full state, or all when no id is given (read-only)",
    arg("service_id", nargs="?", default=None, help="service id (omit for all)"),
    arg("--json-full", dest="json_full", action="store_true",
        help="include the raw live snapshot per service"),
    mutates=False, readonly=True,
)
def cmd_service_status(args, k):
    home = Path(k.home.root)
    data = _merge_rows(home)
    want = args.service_id
    if want is not None:
        data["services"] = [r for r in data["services"] if r["id"] == want]
        if not data["services"]:
            _out(args, {"error": "unknown service", "service": want},
                 f"no service manifest or live child named {want!r}")
            return 1
    if not args.json_full:
        for r in data["services"]:
            r.pop("live", None)
    lines = []
    for r in data["services"]:
        live = r.get("live") or {}
        lines.append(f"{r['id']}: enabled={r['enabled']} policy={r.get('restart_policy')} "
                     f"alive={live.get('alive')} pid={live.get('pid')} "
                     f"restarts={live.get('restarts')} broken={live.get('broken')} "
                     f"health_ok={live.get('health_ok')} lock={live.get('lock_held')}")
    return _emit(args, data, lines or ["no services"])


@command(
    "service restart",
    "chair",
    "ask the running supervisor to restart a child now (request file; next poll honours it)",
    arg("service_id", help="service id from `holon service list`"),
)
def cmd_service_restart(args, k):
    home = Path(k.home.root)
    from holon.execution.supervisor import ChildManager
    from holon.planes.registry import services as svc
    found = svc.discover(home)
    known = set(found["services"]) | set(_live_services(home))
    if args.service_id not in known:
        _out(args, {"error": "unknown service", "service": args.service_id},
             f"no service manifest or live child named {args.service_id!r}")
        return 1
    req = ChildManager.restart_request_path(home, args.service_id)
    req.parent.mkdir(parents=True, exist_ok=True)
    req.write_text(f"restart requested at {__import__('time').time()}\n")
    payload = {"service": args.service_id, "request": str(req),
               "note": "the supervisor's next poll stops the child (SIGTERM→SIGKILL→"
                       "reap) and starts it again; a stopped daemon picks the request "
                       "up never — restart holon.service itself or run the child manually"}
    _out(args, payload, f"restart requested for {args.service_id} — honoured on the "
                        "supervisor's next poll")
    return 0


@command(
    "service enable",
    "chair",
    "enable a discovered service (writes enabled=true into config/services.toml)",
    arg("service_id", help="service id from `holon service list`"),
)
def cmd_service_enable(args, k):
    return _set_enabled(args, k, True)


@command(
    "service disable",
    "chair",
    "disable a discovered service (writes enabled=false; the daemon stops supervising "
    "it on its next discovery — the child is NOT killed, drain it via restart of holon.service)",
    arg("service_id", help="service id from `holon service list`"),
)
def cmd_service_disable(args, k):
    return _set_enabled(args, k, False)


def _set_enabled(args, k, enabled: bool) -> int:
    home = Path(k.home.root)
    from holon.planes.registry import services as svc
    found = svc.discover(home)
    if args.service_id not in found["services"]:
        _out(args, {"error": "unknown service", "service": args.service_id},
             f"no service manifest named {args.service_id!r} — enable a home-only "
             "service by giving it argv in config/services.toml first")
        return 1
    path = svc.set_override(home, args.service_id, {"enabled": enabled})
    payload = {"service": args.service_id, "enabled": enabled, "override_file": str(path),
               "note": "takes effect on the supervisor's next discovery pass"}
    _out(args, payload, f"{args.service_id} {'enabled' if enabled else 'disabled'} "
                        f"(override → {path})")
    return 0


@command(
    "service gc-stale",
    "chair",
    "flag adopted_automations rows whose host unit/crontab line no longer exists "
    "(dry-run unless --apply; never deletes rows — `unadopt` stays the door)",
    arg("--apply", dest="apply", action="store_true",
        help="open deduplicated incidents for failed units (rows are never deleted)"),
    arg("--format", dest="fmt", choices=("text", "json"), default="text"),
)
def cmd_service_gc_stale(args, k):
    from holon.execution import automations
    res = automations.gc_stale_adoptions(k, dry_run=not args.apply)
    lines = [f"adopted rows: {res['rows']}  phantom units: {len(res['phantom'])}  "
             f"dead crons: {len(res['dead_crons'])}  failed units: {len(res['failed'])}  "
             f"incidents opened: {res['incidents']}  dry_run={res['dry_run']}"]
    for p in res["phantom"]:
        lines.append(f"  [phantom] {p['backend']} {p['unit']} (last_seen={p['last_seen']})")
    for c in res["dead_crons"]:
        tag = "commented-out" if c["commented_out"] else "absent"
        lines.append(f"  [dead cron:{tag}] {c['unit'][:80]}")
    for f in res["failed"]:
        lines.append(f"  [failed] {f['backend']} {f['unit']}")
    if res["dry_run"]:
        lines.append("dry-run: nothing written; pass --apply to escalate failed units")
    payload = res
    text = "\n".join(lines) if args.fmt == "text" else json.dumps(payload, indent=2, default=str)
    _out(args, payload, text)
    return 0
