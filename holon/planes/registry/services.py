"""Declarative child-service registry (`holon.planes.registry.services`, Phase 16A).

ONE manifest shape replaces every hand-wired adapter unit: a `service.toml` declares
WHAT a long-lived child is — argv, cwd, env names (never values), restart policy,
backoff, breaker, readiness probe, drain budget, log and lock paths — and the
supervisor turns enabled manifests into `ChildSpec`s. `holon/` contains ZERO adapter
names: discovery is `adapters/*/service*.toml` in the distribution plus an operator
override map at `$HOLON_HOME/config/services.toml`, so disabling `loo-converse` or
re-pointing a port is a home-file edit, never a kernel edit.

Manifest (`service.toml`):

    id               "web-console"                    required, slug-safe
    argv             ["python3", "-m", "adapters.web.server"]    required, non-empty
    cwd              "$KERNEL_ROOT/adapters/web"      optional; $HOLON_HOME/$KERNEL_ROOT expand
    env_passthrough  ["HOLON_WEB_HOSTS"]              key NAMES read from the environment
    env_static       { "HOLON_WEB_PORT" = "8733" }     non-secret strings ONLY — a key that
                                                     names a secret is refused outright
    restart_policy   "always" | "on-failure" | "never"  (default "always")
    backoff_base_s   1     backoff_max_s   60     breaker_threshold   5
    readiness        "none" | "tcp:host:port" | "file_mtime:path:max_age_s"
    drain_timeout_s  15
    log_file         "var/logs/services/<id>.log"     relative → under $HOLON_HOME
    lock_file        "var/locks/service-<id>.lock"    relative → under $HOLON_HOME; false → off
    enabled          true
    order            0     (higher drains first on shutdown)
    required         false (a broken required child degrades the supervisor's report)

`$HOLON_HOME/config/services.toml` overrides by id:

    [services]
    "tg-dashboard" = { enabled = false }
    "web-console"  = { readiness = "tcp:127.0.0.1:9000" }
    "my-job"       = { argv = ["..."], enabled = true }   # a home-only service

Stdlib only (law 1). This module sits in L3 and may import `holon.execution.supervisor`
for `ChildSpec` — the dependency runs planes → execution, never the reverse.
"""

from __future__ import annotations

import json
import os
import re
import socket
import time
import tomllib
from pathlib import Path
from typing import Any

from holon.core import vocab
from holon.core.paths import distribution_root

MANIFEST_GLOB = "service*.toml"
HOME_OVERRIDES = ("config", "services.toml")

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_ENV_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
# A key that NAMES a secret may pass through from the environment (the value never
# touches a manifest) but may NEVER be pinned in `env_static` — a static secret is a
# secret committed to a file, which is the one thing manifests must not become.
_SECRET_KEY_RE = re.compile(
    r"(^|_)(TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIALS?|PRIVATE|KEY|KEYS|APIKEY|API_KEY)(_|$)")

_TOKEN_RE = re.compile(r"\$(HOLON_HOME|KERNEL_ROOT)\b|\$\{(HOLON_HOME|KERNEL_ROOT)\}")

_READINESS_RE = re.compile(r"^(none|tcp:[^:]+:\d+|file_mtime:.+:\d+(?:\.\d+)?)$")

_FIELDS = {
    "id", "argv", "cwd", "env_passthrough", "env_static", "restart_policy",
    "backoff_base_s", "backoff_max_s", "breaker_threshold", "readiness",
    "drain_timeout_s", "log_file", "lock_file", "enabled", "order", "required",
}


class ManifestError(ValueError):
    """A service.toml that cannot be honoured — named file + reason, never silent."""


def _expand(text: str, *, home: Path, kernel_root: Path) -> str:
    def sub(m: re.Match) -> str:
        name = m.group(1) or m.group(2)
        return str(home if name == "HOLON_HOME" else kernel_root)
    return _TOKEN_RE.sub(sub, text)


def _secret_key(key: str) -> bool:
    return bool(_SECRET_KEY_RE.search(key.upper()))


def _check_env_static(env_static: Any, source: str) -> dict[str, str]:
    if env_static is None:
        return {}
    if not isinstance(env_static, dict):
        raise ManifestError(f"{source}: env_static must be a table of strings")
    out: dict[str, str] = {}
    for key, val in env_static.items():
        if not _ENV_NAME_RE.match(str(key)):
            raise ManifestError(f"{source}: env_static key {key!r} is not a valid env name")
        if _secret_key(str(key)):
            raise ManifestError(
                f"{source}: env_static refuses secret-named key {key!r} — "
                "use env_passthrough so the value comes from the environment, "
                "never from a committed file")
        if not isinstance(val, str):
            raise ManifestError(f"{source}: env_static[{key}] must be a string")
        out[str(key)] = val
    return out


def _check_passthrough(names: Any, source: str) -> list[str]:
    if names is None:
        return []
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise ManifestError(f"{source}: env_passthrough must be a list of key names")
    for n in names:
        if not _ENV_NAME_RE.match(n):
            raise ManifestError(f"{source}: env_passthrough name {n!r} is not a valid env name")
    return list(names)


def validate_manifest(raw: dict[str, Any], source: str) -> dict[str, Any]:
    """Shape-check one parsed manifest (repo file or home override that carries argv).
    Returns the normalized field dict; raises ManifestError on anything unusable."""
    if not isinstance(raw, dict):
        raise ManifestError(f"{source}: manifest must be a table")
    unknown = set(raw) - _FIELDS
    if unknown:
        raise ManifestError(f"{source}: unknown field(s) {sorted(unknown)}")
    sid = raw.get("id")
    if not isinstance(sid, str) or not _ID_RE.match(sid):
        raise ManifestError(f"{source}: id must match {_ID_RE.pattern}")
    argv = raw.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        raise ManifestError(f"{source}: argv must be a non-empty list of strings")
    policy = raw.get("restart_policy", "always")
    if policy not in vocab.SERVICE_RESTART_POLICIES:
        raise ManifestError(
            f"{source}: restart_policy must be one of {vocab.SERVICE_RESTART_POLICIES}")
    readiness = raw.get("readiness", "none")
    if not isinstance(readiness, str) or not _READINESS_RE.match(readiness):
        raise ManifestError(
            f"{source}: readiness must be 'none', 'tcp:host:port' or "
            "'file_mtime:path:max_age_s'")
    for key, lo in (("backoff_base_s", 0.0), ("backoff_max_s", 0.0),
                    ("drain_timeout_s", 0.0)):
        v = raw.get(key)
        if v is not None and (not isinstance(v, (int, float)) or isinstance(v, bool) or v < lo):
            raise ManifestError(f"{source}: {key} must be a non-negative number")
    bt = raw.get("breaker_threshold")
    if bt is not None and (not isinstance(bt, int) or isinstance(bt, bool) or bt < 1):
        raise ManifestError(f"{source}: breaker_threshold must be a positive integer")
    for key in ("enabled", "required"):
        v = raw.get(key)
        if v is not None and not isinstance(v, bool):
            raise ManifestError(f"{source}: {key} must be a boolean")
    order = raw.get("order", 0)
    if not isinstance(order, int) or isinstance(order, bool):
        raise ManifestError(f"{source}: order must be an integer")
    for key in ("cwd", "log_file"):
        v = raw.get(key)
        if v is not None and not isinstance(v, str):
            raise ManifestError(f"{source}: {key} must be a string")
    lf = raw.get("lock_file")
    if lf is not None and lf is not False and not isinstance(lf, str):
        raise ManifestError(f"{source}: lock_file must be a string or false")
    cwd = raw.get("cwd")
    return {
        "id": sid,
        "argv": list(argv),
        "cwd": cwd,
        "env_passthrough": _check_passthrough(raw.get("env_passthrough"), source),
        "env_static": _check_env_static(raw.get("env_static"), source),
        "restart_policy": policy,
        "backoff_base_s": float(raw.get("backoff_base_s", 1) or 1),
        "backoff_max_s": float(raw.get("backoff_max_s", 60) or 60),
        "breaker_threshold": int(raw.get("breaker_threshold", 5) or 5),
        "readiness": readiness,
        "drain_timeout_s": float(raw.get("drain_timeout_s", 15) or 15),
        "log_file": raw.get("log_file"),
        "lock_file": raw.get("lock_file"),
        "enabled": bool(raw.get("enabled", True)),
        "order": order,
        "required": bool(raw.get("required", False)),
        "_source": source,
    }


def load_manifest(path: Path) -> dict[str, Any]:
    try:
        raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ManifestError(f"{path}: {type(e).__name__}: {e}") from e
    return validate_manifest(raw, str(path))


def _override_map(home: Path) -> dict[str, dict[str, Any]]:
    """`$HOLON_HOME/config/services.toml` → `{id: {field: value}}`. A malformed file
    is an error entry, not a crash — the repo manifests still stand."""
    path = Path(home).joinpath(*HOME_OVERRIDES)
    if not path.is_file():
        return {}
    try:
        raw = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as e:
        raise ManifestError(f"{path}: {type(e).__name__}: {e}") from e
    services = raw.get("services")
    if services is None:
        return {}
    if not isinstance(services, dict):
        raise ManifestError(f"{path}: [services] must map service ids to override tables")
    out: dict[str, dict[str, Any]] = {}
    for sid, table in services.items():
        if not isinstance(table, dict):
            raise ManifestError(f"{path}: services.{sid} must be a table")
        out[str(sid)] = dict(table)
    return out


def _apply_override(manifest: dict[str, Any], override: dict[str, Any],
                    source: str) -> dict[str, Any]:
    """Merge one override table over a validated manifest. `env_static`/`env_passthrough`
    merge key-wise (an operator tunes one var, not the whole set); every other field
    replaces. The merged result is re-validated so an override cannot smuggle a
    secret-named `env_static` key past the repo file's check."""
    merged = dict(manifest)
    merged.pop("_source", None)
    for key, val in override.items():
        if key not in _FIELDS:
            raise ManifestError(f"{source}: unknown override field {key!r} for "
                                f"service {manifest['id']!r}")
        if key == "env_static" and isinstance(val, dict):
            base = dict(manifest.get("env_static") or {})
            base.update(val)
            merged[key] = base
        elif key == "env_passthrough" and isinstance(val, list):
            merged[key] = list(dict.fromkeys(list(manifest.get("env_passthrough") or []) + val))
        else:
            merged[key] = val
    merged["id"] = manifest["id"]
    return validate_manifest(merged, source)


def discover(home: Path, *, kernel_root: Path | None = None,
             adapter_dirs: list[Path] | None = None) -> dict[str, Any]:
    """All service manifests visible to this instance, merged and validated.

    Returns {"services": {id: manifest}, "errors": [str]}. Repo manifests come from
    `<kernel_root>/adapters/*/service*.toml` (or `adapter_dirs` in tests); the home
    override map then disables, re-policies, or re-points them — and can define a
    home-only service by giving an id that no repo manifest claims.
    """
    home = Path(home)
    kroot = Path(kernel_root) if kernel_root else distribution_root()
    if adapter_dirs is not None:
        dirs = [Path(d) for d in adapter_dirs]
    else:
        adir = kroot / "adapters"
        dirs = sorted(p for p in adir.glob("*") if p.is_dir()) if adir.is_dir() else []
    services: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for d in dirs:
        for path in sorted(d.glob(MANIFEST_GLOB)):
            try:
                m = load_manifest(path)
            except ManifestError as e:
                errors.append(str(e))
                continue
            if m["id"] in services:
                errors.append(f"{path}: duplicate service id {m['id']!r} "
                              f"(already declared by {services[m['id']]['_source']})")
                continue
            services[m["id"]] = m
    try:
        overrides = _override_map(home)
    except ManifestError as e:
        errors.append(str(e))
        overrides = {}
    for sid, table in overrides.items():
        src = str(home.joinpath(*HOME_OVERRIDES))
        if sid in services:
            try:
                services[sid] = _apply_override(services[sid], table, src)
            except ManifestError as e:
                errors.append(str(e))
        elif "argv" in table:
            # A home-only service: the override table IS the manifest (id comes
            # from the key). Same validation, same secret refusal.
            try:
                raw = dict(table)
                raw["id"] = sid
                services[sid] = validate_manifest(raw, src)
            except ManifestError as e:
                errors.append(str(e))
        else:
            errors.append(f"{src}: override for unknown service {sid!r} has no argv "
                          "(to define a home-only service, give it argv)")
    return {"services": services, "errors": errors}


def _readiness_probe(spec_readiness: str, *, home: Path):
    """`readiness` string → `health(child)` callable, or None for 'none'."""
    if spec_readiness == "none":
        return None
    if spec_readiness.startswith("tcp:"):
        _, host, port = spec_readiness.split(":", 2)
        port_i = int(port)

        def _tcp(_child) -> bool:
            try:
                with socket.create_connection((host, port_i), timeout=1.0):
                    return True
            except OSError:
                return False
        return _tcp
    # file_mtime:path:max_age_s — the heartbeat/offset file a surface touches; a
    # stale or missing file is unhealthy (the surface is wedged or never started).
    # The path may glob (`telegram-*-heartbeat`): a surface whose state filename
    # embeds a runtime value (a bot id) still gets a real probe — newest match wins,
    # no match at all is unhealthy.
    _, rest = spec_readiness.split(":", 1)
    path_s, _, age_s = rest.rpartition(":")
    max_age = float(age_s)
    path = Path(_expand(path_s, home=home, kernel_root=distribution_root()))

    def _mtime(_child) -> bool:
        try:
            if any(c in path_s for c in "*?["):
                matches = list(path.parent.glob(path.name))
                if not matches:
                    return False
                newest = max(p.stat().st_mtime for p in matches if p.is_file())
            else:
                newest = path.stat().st_mtime
            return (time.time() - newest) <= max_age
        except (OSError, ValueError):
            return False
    return _mtime


def child_specs(home: Path, *, kernel_root: Path | None = None,
                adapter_dirs: list[Path] | None = None) -> list:
    """Enabled manifests → `ChildSpec`s for `ChildManager.add`. This is the hook the
    CLI binds as `services.child_specs`; `holon/` never names an adapter — the
    manifests do."""
    from holon.execution.supervisor import ChildSpec

    home = Path(home)
    kroot = Path(kernel_root) if kernel_root else distribution_root()
    found = discover(home, kernel_root=kroot, adapter_dirs=adapter_dirs)
    specs = []
    for sid in sorted(found["services"]):
        m = found["services"][sid]
        if not m["enabled"]:
            continue
        env = dict(m["env_static"])
        for name in m["env_passthrough"]:
            if name in os.environ:
                env[name] = os.environ[name]
        argv = [_expand(a, home=home, kernel_root=kroot) for a in m["argv"]]
        cwd = _expand(m["cwd"], home=home, kernel_root=kroot) if m["cwd"] else None
        log_file = m["log_file"] or f"var/logs/services/{sid}.log"
        log_path = Path(log_file)
        if not log_path.is_absolute():
            log_path = home / log_path
        lock_file = m["lock_file"]
        if lock_file is False:
            lock_path = False
        else:
            lock_s = lock_file or f"var/locks/service-{sid}.lock"
            lock_path = Path(lock_s)
            if not lock_path.is_absolute():
                lock_path = home / lock_path
        specs.append(ChildSpec(
            name=sid, argv=argv, env=env, cwd=cwd,
            health=_readiness_probe(m["readiness"], home=home),
            required=bool(m["required"]),
            order=int(m["order"]),
            drain_timeout_s=float(m["drain_timeout_s"]),
            lock_file=lock_path,
            log_file=log_path,
            restart_policy=m["restart_policy"],
            backoff_base=float(m["backoff_base_s"]),
            backoff_max=float(m["backoff_max_s"]),
            breaker_threshold=int(m["breaker_threshold"]),
        ))
    return specs


def status_rows(home: Path, *, kernel_root: Path | None = None,
                adapter_dirs: list[Path] | None = None) -> dict[str, Any]:
    """`holon service list`'s read: every discovered manifest with its enabled flag
    and validation errors — read-only, never spawns anything."""
    home = Path(home)
    kroot = Path(kernel_root) if kernel_root else distribution_root()
    found = discover(home, kernel_root=kroot, adapter_dirs=adapter_dirs)
    rows = []
    for sid in sorted(found["services"]):
        m = found["services"][sid]
        rows.append({
            "id": sid, "enabled": m["enabled"], "argv": m["argv"],
            "restart_policy": m["restart_policy"], "readiness": m["readiness"],
            "order": m["order"], "source": m["_source"],
        })
    return {"services": rows, "errors": found["errors"]}


def _toml_value(v: Any) -> str:
    """Serialize the limited value shapes an override table may hold. Strings go out
    as TOML basic strings via JSON escaping (a strict subset of TOML string syntax)."""
    import json
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    if isinstance(v, str):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, (list, tuple)):
        return "[" + ", ".join(_toml_value(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{k} = {_toml_value(x)}" for k, x in v.items()) + " }"
    raise ManifestError(f"cannot serialize override value {v!r}")


def _dump_overrides(overrides: dict[str, dict[str, Any]]) -> str:
    """`{id: {field: value}}` → the `[services]` TOML text `config/services.toml`
    carries. Deterministic: sorted ids, sorted keys — an enable/disable flip diffs
    as one line, not a rewrite."""
    lines = ["# holon service overrides — written by `holon service enable|disable`.",
             "# Repo manifests live in adapters/*/service*.toml; this file only",
             "# overrides them by id (or defines a home-only service with argv).",
             "", "[services]", ""]
    for sid in sorted(overrides):
        table = overrides[sid]
        inner = ", ".join(f"{k} = {_toml_value(table[k])}" for k in sorted(table))
        lines.append(f"{json.dumps(sid)} = {{ {inner} }}")
    return "\n".join(lines) + "\n"


def set_override(home: Path, service_id: str, fields: dict[str, Any]) -> Path:
    """Merge `fields` into `[services."<id>"]` of `$HOLON_HOME/config/services.toml`
    and write it back — the `holon service enable|disable` door. The file is the
    operator's: existing entries for OTHER services are preserved verbatim through a
    read-modify-write of the parsed map, and the merged result is re-validated by
    `discover` on the next supervisor poll (a bad write is an `errors` entry, never
    a crash)."""
    import json
    home = Path(home)
    path = home.joinpath(*HOME_OVERRIDES)
    overrides = _override_map(home) if path.is_file() else {}
    merged = dict(overrides.get(service_id) or {})
    merged.update(fields)
    overrides[service_id] = merged
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(_dump_overrides(overrides), encoding="utf-8")
    return path


__all__ = [
    "MANIFEST_GLOB", "HOME_OVERRIDES", "ManifestError",
    "discover", "load_manifest", "validate_manifest", "set_override",
    "child_specs", "status_rows",
]
