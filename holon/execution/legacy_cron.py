"""Legacy cron-job protocol parser (L2 leaf module).

Moved from `holon.cli.work` so `holon.execution.ventures` never reaches upward into `cli/`.
`holon.cli.work` and `holon.cli` re-export `legacy_cron` unchanged.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

_READ_KEYS = ("name", "schedule", "description", "no_agent", "script", "deliver", "status")
_FOREIGN_RUNTIME_RE = re.compile(r"^(vps|remote|manual|systemd|off-host|elsewhere|external)\b", re.I)
_PROTOCOL_KEYS = ("skills", "enabled_toolsets")


def legacy_cron(path: Path) -> dict:
    """A legacy cron-job protocol (`cron-jobs/<job>.md`) parsed into operation fields."""
    text = path.read_text()
    meta: dict = {}
    body = text
    if text.startswith("---\n") and "\n---" in text[4:]:
        end = text.index("\n---", 4)
        key = None
        for line in text[4:end].splitlines():
            if line.startswith(("  ", "\t")) and key and not line.strip().startswith("- "):
                meta[key] = f"{meta[key]} {line.strip()}".strip()
            elif line.strip().startswith("- ") and key:
                meta[key] = (meta[key] if isinstance(meta[key], list) else []) + [
                    line.strip()[2:].strip().strip("\"'")
                ]
            elif ":" in line and not line.startswith(" "):
                key, v = line.split(":", 1)
                key, meta[key.strip()] = key.strip(), v.strip().strip("\"'")
        body = text[end + 4:].lstrip("\n")
    pool = path.resolve().parent.parent
    script = None
    if str(meta.get("no_agent")).lower() == "true" and meta.get("script"):
        script = pool / "scripts" / meta["script"]
    title = meta.get("name") or path.stem
    skills = [s for s in (meta.get("skills") or []) if s] if isinstance(meta.get("skills"), list) \
        else ([meta["skills"]] if meta.get("skills") else [])
    toolsets = [s for s in (meta.get("enabled_toolsets") or []) if s] \
        if isinstance(meta.get("enabled_toolsets"), list) \
        else ([meta["enabled_toolsets"]] if meta.get("enabled_toolsets") else [])
    carried = {k: v for k, v in meta.items() if k not in _READ_KEYS}
    protocol = ""
    if skills or toolsets:
        protocol = ("\n\n**Protocol.** This operation runs the "
                    + (", ".join(f"`{s}`" for s in skills) if skills else "no named skill")
                    + ("; it may use " + ", ".join(f"`{t}`" for t in toolsets) if toolsets else "")
                    + ". Load them before the work; they are the protocol, not a suggestion.")
    provenance = (f"\n\n---\nimported from `{path}`\n"
                  "THIS PROTOCOL'S TEXT IS A COPY, taken when the operation was imported. "
                  "THE FILE IS AUTHORITATIVE: the copy does not change when the file does, so a "
                  "body that needs the current protocol reads the file. `holon operation import` "
                  "again refreshes the copy, and the lint's `ref.drift` says when it has not.\n"
                  + "".join(f"{k}: {json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v}\n"
                            for k, v in sorted(carried.items())))
    intent = ((meta.get("description") or "") + protocol + "\n\n" + body.strip() + provenance)[:20000].strip()
    return {
        "title": title,
        "cron": meta.get("schedule", ""),
        "intent": intent,
        "command": (f"python3 {script}" if str(script).endswith(".py") else str(script)) if script else None,
        "deliver": bool(meta.get("deliver")),
        "workdir": str(pool),
        "paused": str(meta.get("status", "active")).strip().strip("'").lower()
        in ("paused", "superseded", "decommissioned", "disabled", "off",
            "retired", "archived", "false", "no", "0"),
        "source": str(path),
        "skills": skills,
        "enabled_toolsets": toolsets,
        "provenance": {"source": str(path), "fields": dict(carried), "dropped": []},
        "foreign_runtime": _FOREIGN_RUNTIME_RE.search(str(meta.get("runtime") or "")) is not None,
    }
