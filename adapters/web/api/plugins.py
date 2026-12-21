"""Read-only declarative plugin-pane projections for `/api/v1/plugins*` (Phase 19A).

Plugins declare `[[panes]]` tables in `holon.plugin.toml`; each pane names a
`kind` (`metrics`, `table`, `markdown`, `json`) and a jailed `source_file`
read from either the plugin root (`source_kind = "plugin"`) or the plugin's
state directory `$HOLON_HOME/var/state/<id>/` (`source_kind = "state"`).

Security contract (non-negotiable):
- No plugin ever ships markup or code — panes are declarative data kinds only,
  and `markdown` is returned as escaped text for the client to render plainly.
- `source_file` must be relative, `..`-free, resolve (symlinks included) inside
  its declared root, never match `holon.core.secrets.is_sensitive_path`
  (E315 parity), and stay under a 256 KiB cap.
- Every route sits behind the same `_gate_auth` lockscreen/Access gate as the
  other `/api/v1/*` reads; nothing here mutates state.
"""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path
from typing import Any

from holon.core.paths import Home
from holon.core import secrets as core_secrets
from holon.core.plugin_hooks import PLUGIN_FILE, plugins_dir

PANE_KINDS = ("metrics", "table", "markdown", "json")
SOURCE_KINDS = ("plugin", "state")
MAX_PANE_BYTES = 256 * 1024

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


class PaneError(RuntimeError):
    """A refused or missing pane read; carries the HTTP status + error code."""

    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def _check_id(value: str, what: str) -> str:
    pid = (value or "").strip()
    if not _ID_RE.match(pid):
        raise PaneError(404, "not_found",
                        f"invalid {what} {value!r}; ids are "
                        "^[a-z0-9][a-z0-9_-]*$")
    return pid


def _manifest(home: Path, plugin_id: str) -> tuple[Path, dict]:
    """(plugin_dir, parsed manifest) or PaneError(404)."""
    pid = _check_id(plugin_id, "plugin id")
    pdir = plugins_dir(home if isinstance(home, Home) else Home(home)) / pid
    mf = pdir / PLUGIN_FILE
    if not pdir.is_dir() or not mf.is_file():
        raise PaneError(404, "not_found",
                        f"plugin {pid!r} is not installed; "
                        "see GET /api/v1/plugins for the installed set")
    try:
        data = tomllib.loads(mf.read_text(encoding="utf-8"))
    except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError) as exc:
        raise PaneError(422, "manifest_invalid",
                        f"{PLUGIN_FILE} for {pid!r} does not parse: {exc}")
    if not isinstance(data, dict):
        raise PaneError(422, "manifest_invalid",
                        f"{PLUGIN_FILE} for {pid!r} is not a table")
    return pdir, data


def _pane_rows(data: dict) -> list[dict]:
    """Normalized `[[panes]]` declarations; malformed entries are dropped."""
    raw = data.get("panes") or (data.get("dashboard") or {}).get("panes") or []
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for p in raw:
        if not isinstance(p, dict):
            continue
        pid = str(p.get("id") or "").strip()
        kind = str(p.get("kind") or "").strip()
        src = str(p.get("source_file") or "").strip()
        if not _ID_RE.match(pid) or kind not in PANE_KINDS or not src:
            continue
        skind = str(p.get("source_kind") or "state").strip()
        if skind not in SOURCE_KINDS:
            skind = "state"
        out.append({
            "id": pid,
            "title": str(p.get("title") or pid),
            "kind": kind,
            "source_kind": skind,
            "source_file": src,
        })
    return out


def _state_root(home: Path, plugin_id: str) -> Path:
    return home / "var" / "state" / plugin_id


def _resolve_source(home: Path, plugin_id: str, pane: dict) -> tuple[Path, Path]:
    """Jailed (resolved_path, root) or PaneError(403/404)."""
    rel = pane["source_file"]
    if Path(rel).is_absolute() or ".." in Path(rel).parts:
        raise PaneError(403, "forbidden",
                        f"pane {pane['id']!r} source_file {rel!r} must be a "
                        "relative path inside its declared root")
    if pane["source_kind"] == "plugin":
        root = plugins_dir(home if isinstance(home, Home) else Home(home)) / plugin_id
    else:
        root = _state_root(home, plugin_id)
    try:
        root_r = root.resolve()
    except OSError as exc:
        raise PaneError(403, "forbidden", f"pane source root unreadable: {exc}")
    candidate = (root / rel)
    try:
        resolved = candidate.resolve()
    except OSError as exc:
        raise PaneError(403, "forbidden", f"pane source unreadable: {exc}")
    if resolved != root_r and not resolved.is_relative_to(root_r):
        raise PaneError(403, "forbidden",
                        f"pane {pane['id']!r} source escapes its root "
                        f"({pane['source_kind']}) — symlink or traversal refused")
    rel_posix = resolved.relative_to(root_r).as_posix() if resolved != root_r else ""
    for check in (Path(rel).as_posix(), rel_posix):
        if not check:
            continue
        sensitive, why = core_secrets.is_sensitive_path(check)
        if sensitive:
            raise PaneError(403, "forbidden",
                            f"pane {pane['id']!r} source {rel!r} refused: "
                            f"{why} (sensitive path, E315 parity)")
    return resolved, root_r


def _availability(home: Path, plugin_id: str, pane: dict) -> tuple[bool, str]:
    """(available, reason-if-not) — never raises for missing state."""
    try:
        resolved, _ = _resolve_source(home, plugin_id, pane)
    except PaneError as exc:
        return False, exc.message
    if not resolved.is_file():
        return False, (f"state file not generated yet: {pane['source_file']} "
                       f"(expected under the pane's {pane['source_kind']} root)")
    try:
        if resolved.stat().st_size > MAX_PANE_BYTES:
            return False, (f"source exceeds the {MAX_PANE_BYTES // 1024} KiB "
                           "pane cap")
    except OSError as exc:
        return False, f"source unreadable: {exc}"
    return True, ""


def list_plugins(home: Path) -> dict:
    """`GET /api/v1/plugins` — installed plugins + declared pane metadata."""
    root = plugins_dir(home if isinstance(home, Home) else Home(home))
    rows: list[dict] = []
    if root.is_dir():
        for d in sorted(p for p in root.iterdir()
                        if p.is_dir() and ".bak-plugin-" not in p.name):
            pid = d.name
            try:
                _check_id(pid, "plugin id")
            except PaneError:
                continue
            data: dict = {}
            ok = False
            mf = d / PLUGIN_FILE
            if mf.is_file():
                try:
                    parsed = tomllib.loads(mf.read_text(encoding="utf-8"))
                    if isinstance(parsed, dict):
                        data, ok = parsed, True
                except (tomllib.TOMLDecodeError, UnicodeDecodeError, OSError):
                    ok = False
            panes = []
            for p in _pane_rows(data):
                available, _reason = _availability(home, pid, p)
                panes.append({
                    "id": p["id"], "title": p["title"], "kind": p["kind"],
                    "source_kind": p["source_kind"], "available": available,
                })
            rows.append({
                "id": pid,
                "version": str(data.get("version") or "") or None,
                "kind": str(data.get("kind") or "") or None,
                "ok": ok,
                "panes": panes,
            })
    return {"plugins": rows}


def _payload_metrics(obj: Any) -> dict | None:
    """Normalize a metrics payload to {items:[{label,value,unit?,hint?}]}."""
    items: list[dict] = []
    if isinstance(obj, dict) and isinstance(obj.get("metrics"), list):
        raw_items = obj["metrics"]
    elif isinstance(obj, list):
        raw_items = obj
    elif isinstance(obj, dict):
        raw_items = [{"label": k, "value": v} for k, v in obj.items()]
    else:
        return None
    for it in raw_items:
        if isinstance(it, dict):
            label = it.get("label") or it.get("name") or it.get("key")
            value = it.get("value", it.get("v"))
        else:
            label, value = None, it
        if label is None or value is None:
            continue
        entry = {"label": str(label), "value": value}
        if it.get("unit") is not None:
            entry["unit"] = str(it["unit"])
        if it.get("hint") is not None:
            entry["hint"] = str(it["hint"])
        items.append(entry)
    return {"items": items} if items else None


def _payload_table(obj: Any) -> dict | None:
    """Normalize to {columns:[...], rows:[{col: val}]} for DataTable."""
    if not isinstance(obj, dict):
        return None
    cols = obj.get("columns")
    rows = obj.get("rows")
    if not isinstance(cols, list) or not cols or not isinstance(rows, list):
        return None
    columns = [str(c) for c in cols]
    out_rows: list[dict] = []
    for r in rows:
        if isinstance(r, dict):
            out_rows.append({c: r.get(c) for c in columns})
        elif isinstance(r, (list, tuple)):
            out_rows.append({c: (r[i] if i < len(r) else None)
                             for i, c in enumerate(columns)})
        else:
            continue
    return {"columns": columns, "rows": out_rows}


def _payload_for(pane: dict, text: str) -> tuple[dict | None, str]:
    """(data, error) — data None + error set means the file parsed badly."""
    kind = pane["kind"]
    if kind == "markdown":
        return {"text": text}, ""
    try:
        obj = json.loads(text)
    except json.JSONDecodeError as exc:
        return None, f"source is not valid JSON for a {kind!r} pane: {exc}"
    if kind == "json":
        return {"value": obj}, ""
    if kind == "metrics":
        data = _payload_metrics(obj)
        return (data, "") if data is not None else (
            None, "metrics pane expects {\"metrics\": [...]} or a flat object")
    if kind == "table":
        data = _payload_table(obj)
        return (data, "") if data is not None else (
            None, "table pane expects {\"columns\": [...], \"rows\": [...]}")
    return None, f"unknown pane kind {kind!r}"


def pane(home: Path, plugin_id: str, pane_id: str) -> dict:
    """`GET /api/v1/plugins/<id>/panes/<pane>` — one jailed pane payload.

    Jail violations (traversal, symlink escape, sensitive path, oversize) are
    hard 403s — the declaration itself is hostile. Only an absent state file
    is a soft `available: false`."""
    _pdir, data = _manifest(home, plugin_id)
    pid = _check_id(plugin_id, "plugin id")
    wanted = _check_id(pane_id, "pane id")
    pane_def = next((p for p in _pane_rows(data) if p["id"] == wanted), None)
    if pane_def is None:
        raise PaneError(404, "not_found",
                        f"plugin {pid!r} declares no pane {wanted!r}")
    meta = {k: pane_def[k] for k in ("id", "title", "kind", "source_kind")}
    resolved, _root = _resolve_source(home, pid, pane_def)  # raises 403
    if not resolved.is_file():
        return {"plugin": pid, "pane": {**meta, "available": False},
                "available": False,
                "reason": (f"state file not generated yet: "
                           f"{pane_def['source_file']!r} (expected under the "
                           f"pane's {pane_def['source_kind']} root)")}
    text = _read_capped(resolved)
    data_out, perr = _payload_for(pane_def, text)
    out = {"plugin": pid, "pane": {**meta, "available": True},
           "available": True}
    if perr:
        out["data"] = None
        out["error"] = perr
    else:
        out["data"] = data_out
    return out


def _read_capped(resolved: Path) -> str:
    try:
        size = resolved.stat().st_size
    except OSError as exc:
        raise PaneError(403, "forbidden", f"pane source unreadable: {exc}")
    if size > MAX_PANE_BYTES:
        raise PaneError(403, "forbidden",
                        f"pane source exceeds the {MAX_PANE_BYTES // 1024} KiB "
                        "cap; refused before read")
    try:
        return resolved.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise PaneError(422, "unreadable",
                        f"pane source is not readable UTF-8 text: {exc}")
