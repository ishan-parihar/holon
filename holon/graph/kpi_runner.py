"""Live `KPI-*` probe runner: measure, persist, and report honestly.

Layer: L1 (`holon.graph.kpi_runner`, imports only `holon.core`, `holon.graph`, stdlib;
the immune hook is reached through `holon.core.runtime_hooks`, never an upward import).

Closes the `[STILL_OPEN]` gap from `_audit/HOLON_LATEST_STATE_DELTA.md` §2.6: probe
files declared `query_or_cmd` + `kpi_target` but nothing ever executed them, so
`kpi_actual` stayed empty and `compute_attainment` reported `0 measured / N unmeasured`.

Safety contract (fail-closed, zero side effects beyond the two declared sinks):

* `sql_scalar:` opens the shard strictly via SQLite URI `mode=ro`, accepts only a
  single `SELECT`/`WITH` statement, enforces a wall-clock timeout, and demands
  exactly one row x one column.
* `json_field:` / `file_mtime_age_h:` read inside the probe's own repo (or `$HOLON_HOME`
  via a `@home/` prefix); `..` traversal and `is_sensitive_path` hits are refused.
* `cmd:` runs `subprocess.run(shlex.split(...), shell=False, timeout=15)` ONLY when the
  executable resolves inside the repo's `scripts/`/`guards/` or is an allowlisted
  read-only `holon` subcommand. Shell metacharacters are rejected outright.
* Writes are exactly three sinks: gitignored `$HOLON_HOME/var/telemetry/kpi_history.jsonl`
  (every recorded run), the derived `$HOLON_HOME/var/telemetry/kpi_series.db` SQLite
  time-series (WAL + `synchronous=FULL`, TTL-pruned), and — only under `apply=True` —
  the probe file's own frontmatter (`kpi_actual`, `kpi_measured_at`, `kpi_status`),
  atomically, only when the value moved beyond `epsilon` or `kpi_measured_at` is absent.

Phase 23A additions: `stale_after_h` freshness decay (tier-based defaults),
`miss_threshold_k` incident hysteresis (`consecutive_misses`), and `metric_role` /
`tier` triad metadata — all optional and backwards-compatible with Phase 17A probes.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sqlite3
import subprocess
import tempfile
import time
import urllib.parse
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from holon.core import runtime_hooks
from holon.core.secrets import is_sensitive_path
from holon.graph.adr_normalize import split_frontmatter
from holon.graph.loader import _iter_entity_files, _parse_frontmatter

# ── constants ──────────────────────────────────────────────────────────────

HISTORY_REL = Path("var/telemetry/kpi_history.jsonl")
STATE_REL = Path("var/telemetry/kpi_probe_state.json")
SERIES_REL = Path("var/telemetry/kpi_series.db")
PROBE_TIMEOUT_S = 15.0
SQL_TIMEOUT_S = 10.0
DEFAULT_EPSILON = 0.001
SERIES_TTL_DAYS = 180.0

# Statuses that count as a failed measurement for hysteresis (`consecutive_misses`)
# and for the immune failure hook. `unconfigured`/`paused` never reach this set.
FAIL_STATUSES = frozenset({"miss", "error", "stale"})

# Phase 23A tier model: `tier` is honest metadata (T0 real-time .. T3 slow), defaulting
# to T1 when omitted. Tier drives the DEFAULT freshness window and miss threshold; an
# explicit `stale_after_h` / `miss_threshold_k` always wins, and a legacy freshness
# declaration (`probe_interval_h`/`window_h`/`cadence`) still beats the tier default so
# Phase 17A probes keep their declared windows.
_TIER_VALUES = frozenset({"T0", "T1", "T2", "T3"})
STALE_AFTER_TIER_H = {"T1": 2.0, "T2": 36.0, "T3": 240.0}  # T0: no decay default
MISS_THRESHOLD_TIER = {"T0": 1, "T1": 3, "T2": 2, "T3": 1}
METRIC_ROLES = frozenset({"outcome", "leading", "counter"})

_WINDOW_HOURS = {
    "hourly": 1.0, "hour": 1.0, "h": 1.0,
    "daily": 24.0, "day": 24.0, "d": 24.0,
    "weekly": 168.0, "week": 168.0, "w": 168.0,
    "monthly": 720.0, "month": 720.0, "m": 720.0,
}

# `cmd:` may invoke the holon CLI itself only for verbs that cannot mutate the instance.
_HOLON_READONLY_VERBS = (
    "graph critical-path", "graph check-adr", "graph dag", "graph impact",
    "graph qa", "graph tree", "graph validate", "guide", "help", "doctor",
    "lint", "status", "version", "whoami",
)

_CMD_METACHAR_RE = re.compile(r"[;|&<>`$()\n]")
_KV_LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)\s*:\s*(.*)$")
_NUM_RE = re.compile(r"^-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?$")
_SQL_HEAD_RE = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)
_FORBIDDEN_SQL_RE = re.compile(
    r"\b(ATTACH|DETACH|PRAGMA|VACUUM|REINDEX|CREATE|DROP|ALTER|INSERT|UPDATE|DELETE|"
    r"REPLACE|MERGE|COPY|GRANT|REVOKE|TRUNCATE|LOAD_EXTENSION)\b",
    re.IGNORECASE,
)

ERROR_CODES = frozenset({
    "UNSAFE_PROBE", "SENSITIVE_PATH", "PATH_TRAVERSAL", "SQL_NOT_READONLY",
    "MISSING_TARGET", "NO_READING", "EVAL_TIMEOUT", "EVAL_ERROR",
})


class ProbeSpecError(ValueError):
    """A probe spec failed validation; `code` is one of ERROR_CODES."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class ProbeSpec:
    """A validated, typed probe specification."""

    kind: str                       # sql_scalar | json_field | file_mtime_age_h | cmd
    raw: str
    target: str = ""                # shard role/path for sql_scalar
    sql: str = ""
    rel_path: str = ""
    key_path: tuple[str, ...] = ()
    argv: tuple[str, ...] = ()


@dataclass
class ProbeRow:
    """One probe's outcome for a run — the unit `run_kpi_probes` reports and persists."""

    repo: str
    kpi_id: str
    path: str
    status: str                    # ok | miss | stale | error | paused | unconfigured
    actual: float | None = None
    target: float | None = None
    attainment: float | None = None
    measured: str = ""             # ISO timestamp of THIS evaluation
    duration_ms: int = 0
    error_code: str = ""
    error: str = ""
    paused: bool = False
    applied: bool = False          # frontmatter was rewritten this run
    consecutive_misses: int = 0    # trailing miss/error/stale count incl. this run
    detail: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo": self.repo, "kpi_id": self.kpi_id, "path": self.path,
            "status": self.status, "actual": self.actual, "target": self.target,
            "attainment": self.attainment, "measured": self.measured,
            "duration_ms": self.duration_ms, "error_code": self.error_code,
            "error": self.error, "paused": self.paused, "applied": self.applied,
            "consecutive_misses": self.consecutive_misses,
            "detail": self.detail,
        }


# ── spec parsing & validation ──────────────────────────────────────────────

def _norm_rel(rel: str) -> str:
    return rel.replace("\\", "/").lstrip("/")


def _resolve_repo_path(repo_root: Path, home: Path, rel: str) -> Path:
    """Resolve a probe-relative path under the repo (or `$HOLON_HOME` via `@home/`)."""
    rel = _norm_rel(rel.strip())
    if not rel:
        raise ProbeSpecError("MISSING_TARGET", "empty path in probe spec")
    if rel.startswith("@home/"):
        base, rel_posix = home, rel[len("@home/"):]
    else:
        base, rel_posix = repo_root, rel
    if not rel_posix or ".." in rel_posix.split("/"):
        raise ProbeSpecError("PATH_TRAVERSAL", f"path traversal refused: {rel!r}")
    hit, reason = is_sensitive_path(rel_posix)
    if hit:
        raise ProbeSpecError("SENSITIVE_PATH", f"{rel_posix!r}: {reason}")
    cand = (base / rel_posix).resolve()
    try:
        cand.relative_to(base.resolve())
    except ValueError:
        raise ProbeSpecError("PATH_TRAVERSAL", f"path escapes allowed root: {rel!r}") from None
    return cand


def _resolve_shard_or_path(home: Path, target: str) -> Path:
    """`sql_scalar:` target: a shard role (`holding`, `telemetry`, `venture:<slug>`,
    `service:<slug>`, `memory:<scope>`) or a `.db` path under `$HOLON_HOME`."""
    t = target.strip()
    if not t:
        raise ProbeSpecError("MISSING_TARGET", "sql_scalar: missing shard/path target")
    if t.endswith((".db", ".sqlite", ".sqlite3")) or "/" in t:
        rel = _norm_rel(t)
        if ".." in rel.split("/"):
            raise ProbeSpecError("PATH_TRAVERSAL", f"db path traversal refused: {t!r}")
        hit, reason = is_sensitive_path(rel)
        if hit:
            raise ProbeSpecError("SENSITIVE_PATH", f"{rel!r}: {reason}")
        cand = (home / rel).resolve()
        try:
            cand.relative_to(home.resolve())
        except ValueError:
            raise ProbeSpecError("PATH_TRAVERSAL", f"db path escapes home: {t!r}") from None
        return cand
    from holon.core.shards import ShardRouter  # L0 — allowed at L1
    role, _, scope = t.partition(":")
    try:
        return ShardRouter(home).shard_path(role.strip(), scope.strip() or None)
    except ValueError as exc:
        raise ProbeSpecError("MISSING_TARGET", f"sql_scalar: unknown shard {t!r}: {exc}") from exc


def _validate_sql(sql: str) -> str:
    """Hard-reject anything that is not ONE read-only SELECT/WITH statement."""
    s = sql.strip().rstrip(";").strip()
    if not s:
        raise ProbeSpecError("SQL_NOT_READONLY", "sql_scalar: empty statement")
    if ";" in s:
        raise ProbeSpecError("SQL_NOT_READONLY", "sql_scalar: multiple statements refused")
    if not _SQL_HEAD_RE.match(s):
        raise ProbeSpecError("SQL_NOT_READONLY", "sql_scalar: only SELECT/WITH allowed")
    m = _FORBIDDEN_SQL_RE.search(s)
    if m:
        raise ProbeSpecError("SQL_NOT_READONLY", f"sql_scalar: forbidden token {m.group(0)!r}")
    return s


def _inside_repo_scripts(repo_root: Path, rel: str) -> bool:
    """True when `rel` resolves to a real file under the repo's scripts//guards/."""
    p = (repo_root / _norm_rel(rel)).resolve()
    try:
        p.relative_to(repo_root.resolve())
    except ValueError:
        return False
    norm = _norm_rel(rel)
    return p.is_file() and (norm.startswith("scripts/") or norm.startswith("guards/"))


def _resolve_cmd_argv(repo_root: Path, raw_argv: str) -> tuple[str, ...]:
    """Validate a `cmd:` payload into a safe argv (shell=False at exec time)."""
    try:
        argv = tuple(shlex.split(raw_argv))
    except ValueError as exc:
        raise ProbeSpecError("UNSAFE_PROBE", f"cmd: unparseable argv: {exc}") from exc
    if not argv:
        raise ProbeSpecError("MISSING_TARGET", "cmd: empty argv")
    for tok in argv:
        if _CMD_METACHAR_RE.search(tok):
            raise ProbeSpecError(
                "UNSAFE_PROBE", f"cmd: shell metacharacter in argument {tok!r}")
    exe = argv[0]
    base = Path(exe).name

    if base == "holon":
        # longest-prefix match against the read-only allowlist
        rest = list(argv[1:])
        verb = ""
        for allowed in _HOLON_READONLY_VERBS:
            parts = allowed.split()
            if rest[: len(parts)] == parts:
                verb = allowed
                break
        if not verb:
            raise ProbeSpecError(
                "UNSAFE_PROBE",
                f"cmd: `holon {' '.join(rest[:2]) or '?'}` is not a read-only allowlisted verb")
        return argv

    interpreters = {"python", "python3", "sh", "bash", "node"} | {
        f"python3.{v}" for v in range(6, 20)
    }
    if base in interpreters:
        if len(argv) < 2 or not _inside_repo_scripts(repo_root, argv[1]):
            raise ProbeSpecError(
                "UNSAFE_PROBE", f"cmd: {argv[1] if len(argv) > 1 else ''!r} "
                "does not resolve inside scripts//guards/")
        return argv

    # A path-like or bare executable must live inside the repo's scripts//guards/.
    if "/" in exe or exe.startswith("."):
        if not _inside_repo_scripts(repo_root, exe):
            raise ProbeSpecError(
                "UNSAFE_PROBE", f"cmd: {exe!r} does not resolve inside scripts//guards/")
        return argv
    for sub in ("scripts", "guards"):
        if (repo_root / sub / exe).is_file():
            return argv
    raise ProbeSpecError(
        "UNSAFE_PROBE", f"cmd: {exe!r} is not a repo script/guard or allowlisted holon verb")


def parse_probe_spec(raw: Any, *, repo_root: Path, home: Path) -> ProbeSpec:
    """Parse `query_or_cmd` (or a typed `probe_spec`) into a validated ProbeSpec.

    Bare strings with no `type:` prefix are treated as `cmd:` payloads — the live
    schema's `query_or_cmd: "python3 scripts/x.py"` form.
    """
    spec = str(raw or "").strip()
    if not spec:
        raise ProbeSpecError("MISSING_TARGET", "probe has no query_or_cmd/spec")
    kind, _, rest = spec.partition(":")
    kind = kind.strip().lower()
    if kind in ("sql_scalar", "json_field", "file_mtime_age_h", "cmd") and rest.strip():
        payload = rest.strip()
    else:
        kind, payload = "cmd", spec

    if kind == "sql_scalar":
        target, _, sql = payload.partition(":")
        if not sql.strip():
            raise ProbeSpecError("MISSING_TARGET", "sql_scalar: missing SELECT after target:")
        _resolve_shard_or_path(home, target)  # validate eagerly
        return ProbeSpec(kind=kind, raw=spec, target=target.strip(),
                         sql=_validate_sql(sql))
    if kind == "json_field":
        rel, _, key = payload.partition(":")
        if not rel.strip() or not key.strip():
            raise ProbeSpecError("MISSING_TARGET", "json_field: needs <path>:<dotted.key>")
        _resolve_repo_path(repo_root, home, rel)
        keys = tuple(k for k in key.strip().split(".") if k)
        if not keys:
            raise ProbeSpecError("MISSING_TARGET", "json_field: empty key path")
        return ProbeSpec(kind=kind, raw=spec, rel_path=rel.strip(), key_path=keys)
    if kind == "file_mtime_age_h":
        _resolve_repo_path(repo_root, home, payload)
        return ProbeSpec(kind=kind, raw=spec, rel_path=payload.strip())
    if kind == "cmd":
        return ProbeSpec(kind=kind, raw=spec, argv=_resolve_cmd_argv(repo_root, payload))
    raise ProbeSpecError("UNSAFE_PROBE", f"unknown probe spec kind {kind!r}")


# ── evaluators (bounded, read-only, $0) ────────────────────────────────────

def _sql_scalar(home: Path, spec: ProbeSpec) -> Any:
    path = _resolve_shard_or_path(home, spec.target)
    if not path.is_file():
        raise ProbeSpecError("MISSING_TARGET", f"sql_scalar: db not found: {path}")
    encoded = urllib.parse.quote(str(path.resolve()), safe="/")
    conn = sqlite3.connect(f"file:{encoded}?mode=ro", uri=True, timeout=5.0,
                           isolation_level=None)
    try:
        deadline = time.monotonic() + SQL_TIMEOUT_S
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 1000)
        cur = conn.execute(spec.sql)
        row = cur.fetchone()
        if row is None:
            return None
        if cur.fetchone() is not None:
            raise ProbeSpecError("SQL_NOT_READONLY", "sql_scalar: expected exactly one row")
        if len(row) != 1:
            raise ProbeSpecError("SQL_NOT_READONLY", "sql_scalar: expected one column")
        return row[0]
    except sqlite3.OperationalError as exc:
        if "interrupted" in str(exc).lower():
            raise ProbeSpecError("EVAL_TIMEOUT", f"sql_scalar exceeded {SQL_TIMEOUT_S}s") from exc
        raise ProbeSpecError("EVAL_ERROR", f"sql_scalar: {exc}") from exc
    finally:
        conn.close()


def _dig_key(obj: Any, keys: tuple[str, ...]) -> Any:
    cur = obj
    for k in keys:
        if isinstance(cur, dict):
            if k not in cur:
                raise KeyError(k)
            cur = cur[k]
        elif isinstance(cur, list):
            try:
                cur = cur[int(k)]
            except (ValueError, IndexError) as exc:
                raise KeyError(k) from exc
        else:
            raise KeyError(k)
    return cur


def _json_field(repo_root: Path, home: Path, spec: ProbeSpec) -> Any:
    path = _resolve_repo_path(repo_root, home, spec.rel_path)
    if not path.is_file():
        raise ProbeSpecError("MISSING_TARGET", f"json_field: file not found: {spec.rel_path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ProbeSpecError("EVAL_ERROR", f"json_field: unreadable JSON: {exc}") from exc
    try:
        return _dig_key(data, spec.key_path)
    except KeyError as exc:
        raise ProbeSpecError(
            "MISSING_TARGET",
            f"json_field: key {'.'.join(spec.key_path)!r} missing ({exc})") from exc


def _file_mtime_age_h(repo_root: Path, home: Path, spec: ProbeSpec) -> float:
    path = _resolve_repo_path(repo_root, home, spec.rel_path)
    if not path.is_file():
        raise ProbeSpecError("MISSING_TARGET",
                             f"file_mtime_age_h: not found: {spec.rel_path}")
    return round(max(0.0, (time.time() - path.stat().st_mtime) / 3600.0), 4)


def _cmd_scalar(repo_root: Path, spec: ProbeSpec) -> Any:
    argv = [str(a) for a in spec.argv]
    # A bare script name validated against scripts//guards/ runs by absolute path.
    if "/" not in argv[0] and Path(argv[0]).name == argv[0] and argv[0] != "holon":
        for sub in ("scripts", "guards"):
            cand = repo_root / sub / argv[0]
            if cand.is_file():
                argv[0] = str(cand)
                break
    try:
        proc = subprocess.run(
            argv, shell=False, cwd=str(repo_root), timeout=PROBE_TIMEOUT_S,
            capture_output=True, text=True)
    except subprocess.TimeoutExpired as exc:
        raise ProbeSpecError("EVAL_TIMEOUT", f"cmd exceeded {PROBE_TIMEOUT_S}s") from exc
    except OSError as exc:
        raise ProbeSpecError("EVAL_ERROR", f"cmd: {exc}") from exc
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise ProbeSpecError(
            "EVAL_ERROR",
            f"cmd exited {proc.returncode}: {(tail[-1] if tail else '')[:200]}")
    out = (proc.stdout or "").strip()
    if not out:
        raise ProbeSpecError("NO_READING", "cmd produced no stdout")
    try:
        val = json.loads(out)
    except json.JSONDecodeError:
        val = None
    if isinstance(val, dict):
        for key in ("value", "actual", "kpi_actual", "result", "reading"):
            if key in val:
                return val[key]
        raise ProbeSpecError("NO_READING", "cmd JSON has no value/actual/result key")
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return val
    for line in reversed(out.splitlines()):
        s = line.strip().strip('"\'')
        if not s:
            continue
        if _NUM_RE.match(s):
            return float(s) if ("." in s or "e" in s.lower()) else int(s)
        low = s.lower()
        if low in ("true", "false"):
            return low == "true"
        raise ProbeSpecError("NO_READING", f"cmd stdout not numeric: {s[:80]!r}")
    raise ProbeSpecError("NO_READING", "cmd produced no stdout")


def evaluate(repo_root: Path, home: Path, spec: ProbeSpec) -> Any:
    """Run one validated spec; raises ProbeSpecError on any failure."""
    if spec.kind == "sql_scalar":
        return _sql_scalar(home, spec)
    if spec.kind == "json_field":
        return _json_field(repo_root, home, spec)
    if spec.kind == "file_mtime_age_h":
        return _file_mtime_age_h(repo_root, home, spec)
    if spec.kind == "cmd":
        return _cmd_scalar(repo_root, spec)
    raise ProbeSpecError("UNSAFE_PROBE", f"unknown spec kind {spec.kind!r}")


# ── comparator / attainment ────────────────────────────────────────────────

def _parse_num(v: Any) -> float | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().strip('"\'')
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _comparator(fields: dict[str, Any]) -> tuple[str, float | None, float | None]:
    """Resolve `(op, target, bound2)` from probe frontmatter fields.

    `kpi_op`/`comparator` may be `>= <= > < == != range`; `range` reads
    `kpi_min`/`kpi_max` or a `lo..hi` target. Default op follows `kpi_direction`.
    """
    op = str(fields.get("kpi_op") or fields.get("comparator") or "").strip().lower()
    target_raw = fields.get("kpi_target")
    if target_raw in (None, ""):
        target_raw = fields.get("target_value")
    rng = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*\.\.\s*(-?\d+(?:\.\d+)?)\s*$",
                   str(target_raw or ""))
    if rng:
        return "range", float(rng.group(1)), float(rng.group(2))
    target = _parse_num(target_raw)
    if not op:
        direction = str(fields.get("kpi_direction") or "").strip().lower()
        op = "<=" if "lower" in direction else ">="
    if op == "range":
        return "range", _parse_num(fields.get("kpi_min")), _parse_num(fields.get("kpi_max"))
    return op, target, None


def _passes(op: str, actual: float, target: float | None,
            bound2: float | None) -> bool | None:
    if op == "range":
        if target is None or bound2 is None:
            return None
        return target <= actual <= bound2
    if target is None:
        return None
    if op in (">=", "=<"):
        return actual >= target
    if op == ">":
        return actual > target
    if op == "<=":
        return actual <= target
    if op == "<":
        return actual < target
    if op in ("==", "=", "eq"):
        return actual == target
    if op in ("!=", "ne"):
        return actual != target
    return None


def _attainment(op: str, actual: float, target: float | None,
                bound2: float | None) -> float | None:
    """Honest 0..1 attainment: `None` whenever a numeric basis is missing — never fabricated."""
    if op == "range":
        if target is None or bound2 is None:
            return None
        return 1.0 if target <= actual <= bound2 else 0.0
    if target is None:
        return None
    if op in (">=", ">", "=<"):
        if target <= 0:
            return 1.0 if actual >= target else 0.0
        return max(0.0, min(1.0, actual / target))
    if op in ("<=", "<"):
        if actual <= 0:
            return 1.0 if target >= 0 else None
        if target <= 0:
            return 0.0 if actual > target else 1.0
        return max(0.0, min(1.0, target / actual))
    if op in ("==", "=", "eq"):
        return 1.0 if actual == target else 0.0
    if op in ("!=", "ne"):
        return 0.0 if actual == target else 1.0
    return None


# ── frontmatter persistence (atomic, order-preserving) ─────────────────────

def _fm_scalar(v: Any) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return repr(v)
    s = str(v)
    if not s or _NUM_RE.match(s) or s.lower() in ("true", "false"):
        return s
    return '"' + s.replace('"', "'") + '"'


def _update_frontmatter(path: Path, updates: dict[str, Any]) -> bool:
    """Atomically set frontmatter keys, preserving field order and body prose.

    Existing keys are rewritten in place; new keys append before the closing `---`.
    Returns True when the file changed.
    """
    text = path.read_text(encoding="utf-8")
    fm, _body = split_frontmatter(text)
    if fm is None or not text.startswith("---\n"):
        return False
    end = text.find("\n---", 4)
    if end < 0:
        return False
    lines = fm.splitlines()
    seen: set[str] = set()
    out: list[str] = []
    for line in lines:
        m = _KV_LINE_RE.match(line)
        if m and m.group(1) in updates:
            key = m.group(1)
            out.append(f"{key}: {_fm_scalar(updates[key])}")
            seen.add(key)
        else:
            out.append(line)
    for key, val in updates.items():
        if key not in seen:
            out.append(f"{key}: {_fm_scalar(val)}")
    new_text = "---\n" + "\n".join(out) + text[end:]
    if new_text == text:
        return False
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(new_text)
        os.replace(tmp, path)
    except BaseException:
        with suppress(OSError):
            os.unlink(tmp)
        raise
    return True


# ── probe discovery ────────────────────────────────────────────────────────

def _probe_files(repo_root: Path) -> list[Path]:
    """KPI-*.md files under the repo's objectives tree (read-only scan)."""
    out: list[Path] = []
    for rel, md in _iter_entity_files(repo_root):
        if Path(rel).name.upper().startswith("KPI-") and md.is_file():
            out.append(md)
    return sorted(set(out))


def _window_hours(fields: dict[str, Any]) -> float | None:
    for key in ("probe_interval_h", "window_h"):
        v = _parse_num(fields.get(key))
        if v is not None and v > 0:
            return v
    cadence = str(fields.get("cadence") or fields.get("window") or "").strip().lower()
    return _WINDOW_HOURS.get(cadence)


# ── Phase 23A metadata: tier / metric_role / stale_after_h / miss_threshold_k ──

def _kpi_tier(fields: dict[str, Any]) -> str:
    """Effective measurement tier; honestly defaults to `"T1"` when omitted/invalid."""
    t = str(fields.get("tier") or "").strip().upper()
    return t if t in _TIER_VALUES else "T1"


def _metric_role(fields: dict[str, Any]) -> str | None:
    """`outcome | leading | counter` triad role, or None when undeclared."""
    r = str(fields.get("metric_role") or fields.get("kpi_role") or "").strip().lower()
    return r if r in METRIC_ROLES else None


def _stale_after_hours(fields: dict[str, Any]) -> float | None:
    """Freshness-decay window in hours.

    Precedence: explicit `stale_after_h` > legacy freshness declarations
    (`probe_interval_h`/`window_h`/`cadence`, Phase 17A behaviour) > the tier
    default (`T1: 2h`, `T2: 36h`, `T3: 240h`; `T0` declares no decay). `None`
    means the persisted reading never expires on its own.
    """
    v = _parse_num(fields.get("stale_after_h"))
    if v is not None and v > 0:
        return v
    legacy = _window_hours(fields)
    if legacy is not None:
        return legacy
    return STALE_AFTER_TIER_H.get(_kpi_tier(fields))


def _miss_threshold(fields: dict[str, Any]) -> int:
    """Consecutive miss/error/stale count before `immune.record_failure` fires.

    Explicit `miss_threshold_k` wins; an explicitly declared `tier` applies its
    default (`T0: 1`, `T1: 3`, `T2: 2`, `T3: 1`) so a single blip no longer opens
    an incident on fast tiers. A probe declaring NEITHER keeps the Phase 17A
    contract — emit on every failure (dedup lives in `record_failure`'s
    hit_count) — so hysteresis is opt-in via the v2 metadata fields.
    """
    v = _parse_num(fields.get("miss_threshold_k"))
    if v is not None and v >= 1:
        return int(v)
    t = str(fields.get("tier") or "").strip().upper()
    if t in _TIER_VALUES:
        return MISS_THRESHOLD_TIER[t]
    return 1


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _parse_iso(s: Any) -> datetime | None:
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _emit_immune(home: Path, row: ProbeRow) -> None:
    """Deduplicated failure hook: `immune.record_failure` when the plane is wired.

    Dedup is structural — `record_failure` keys incidents on
    `(repo, process_id, failure_class, normalized_sig)`, so `(repo, kpi_id,
    kpi_<status>)` collapses repeats into `hit_count` instead of spamming rows.
    """
    rec = runtime_hooks.get("immune.record_failure")
    if rec is None:
        return
    try:
        from holon.planes.immune.incidents import default_immune_db_path  # lazy L3 reach
        rec(
            default_immune_db_path(home),
            repo=row.repo,
            process_id=row.kpi_id,
            failure_class=f"kpi_{row.status}",
            error_text=f"{row.kpi_id} probe {row.status}: {(row.error or '')[:300]}",
            title=f"KPI {row.kpi_id} {row.status}",
            evidence=(row.error or f"actual={row.actual}")[:500],
            owner_altitude="hod",
            source="kpi_runner",
        )
    except Exception:
        pass  # telemetry must never crash the batch


def _resolve_immune_ok(home: Path, rows: list[ProbeRow]) -> None:
    """A KPI that evaluated `ok` on a complete scope run resolves its own
    `kpi_miss`/`kpi_error`/`kpi_stale` incident — the miss→ok transition had no
    resolve path, so every recovered KPI left a permanent open row. Per-process
    granularity (`repo`, `kpi_id`), never a sweep-wide sweep: only positive
    evidence for THAT probe closes ITS rows."""
    ok = [r for r in rows if r.status == "ok"]
    if not ok:
        return
    rec = runtime_hooks.get("immune.resolve_process")
    if rec is None:
        return
    try:
        from holon.planes.immune.incidents import default_immune_db_path  # lazy L3 reach
        db = default_immune_db_path(home)
        for r in ok:
            rec(db, repo=r.repo, process_id=r.kpi_id,
                failure_classes=("kpi_miss", "kpi_error", "kpi_stale"),
                reason="check_passed")
    except Exception:
        pass  # telemetry must never crash the batch


def _append_history(hist_path: Path, row: ProbeRow) -> None:
    hist_path.parent.mkdir(parents=True, exist_ok=True)
    rec = {
        "ts": row.measured, "repo": row.repo, "kpi_id": row.kpi_id,
        "measures": row.detail.get("measures", ""), "actual": row.actual,
        "target": row.target, "status": row.status,
        "duration_ms": row.duration_ms, "error_code": row.error_code,
    }
    with open(hist_path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False, separators=(",", ":")) + "\n")


# ── derived time-series store: var/telemetry/kpi_series.db ─────────────────
#
# `kpi_history.jsonl` stays the append-only audit log; `kpi_series.db` is the
# queryable derivative (trends, hysteresis counts, board deltas). It is derived
# state — rebuildable from the JSONL — so it is written only on recorded runs
# (`dry_run` touches nothing) and pruned to `SERIES_TTL_DAYS`.

_SERIES_SCHEMA = """
CREATE TABLE IF NOT EXISTS kpi_samples(
  id INTEGER PRIMARY KEY,
  ts TEXT NOT NULL,
  repo TEXT NOT NULL,
  kpi_id TEXT NOT NULL,
  tier TEXT,
  measures TEXT,
  actual REAL,
  target REAL,
  status TEXT,
  duration_ms INTEGER,
  error_code TEXT
);
CREATE INDEX IF NOT EXISTS idx_kpi_samples_kpi ON kpi_samples(repo, kpi_id, ts);
"""


def _series_connect(home: Path) -> sqlite3.Connection | None:
    """Open (creating) the series DB with house pragmas; None when unavailable.

    `WAL + synchronous=FULL + busy_timeout=30000` matches every other Holon
    SQLite store: readers never block the writer and a crash cannot lose a
    committed sample.
    """
    try:
        path = Path(home) / SERIES_REL
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=30.0)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA busy_timeout=30000")
        conn.executescript(_SERIES_SCHEMA)
        return conn
    except sqlite3.Error:
        return None


def _series_path(home: Path | str) -> Path:
    return Path(home) / SERIES_REL


def _sample_dict(row: sqlite3.Row | tuple) -> dict[str, Any]:
    keys = ("ts", "actual", "target", "status", "duration_ms", "error_code")
    if isinstance(row, sqlite3.Row):
        return {k: row[k] for k in keys}
    return dict(zip(keys, row, strict=True))


def _insert_sample(conn: sqlite3.Connection, row: ProbeRow, dt: datetime) -> int:
    """Append one sample, prune expired rows, and return `consecutive_misses`.

    The count is the trailing run of `FAIL_STATUSES` (`miss`/`error`/`stale`)
    ending at this KPI's newest sample — inclusive of the row just written, so
    the caller compares it directly against `miss_threshold_k`.
    """
    conn.execute(
        "INSERT INTO kpi_samples"
        "(ts, repo, kpi_id, tier, measures, actual, target, status, duration_ms, error_code)"
        " VALUES (?,?,?,?,?,?,?,?,?,?)",
        (_iso(dt), row.repo, row.kpi_id,
         row.detail.get("tier") or None, row.detail.get("measures") or None,
         row.actual, row.target, row.status, row.duration_ms,
         row.error_code or None))
    cutoff = _iso(dt - timedelta(days=SERIES_TTL_DAYS))
    conn.execute("DELETE FROM kpi_samples WHERE ts < ?", (cutoff,))
    conn.commit()
    consec = 0
    for (status,) in conn.execute(
            "SELECT status FROM kpi_samples WHERE repo = ? AND kpi_id = ?"
            " ORDER BY ts DESC, id DESC LIMIT 64",
            (row.repo, row.kpi_id)):
        if status in FAIL_STATUSES:
            consec += 1
        else:
            break
    return consec


def _trailing_misses(conn: sqlite3.Connection, repo: str, kpi_id: str) -> int:
    consec = 0
    for (status,) in conn.execute(
            "SELECT status FROM kpi_samples WHERE repo = ? AND kpi_id = ?"
            " ORDER BY ts DESC, id DESC LIMIT 64",
            (repo, kpi_id)):
        if status in FAIL_STATUSES:
            consec += 1
        else:
            break
    return consec


def get_kpi_trend(
    home: Path | str,
    repo: str,
    kpi_id: str,
    window_days: float = 7,
) -> dict[str, Any]:
    """Read-only 7-day (default) trend for one KPI from `kpi_series.db`.

    The window is anchored at the KPI's LATEST sample, not wall-clock now, so a
    trend stays meaningful for a paused or unscheduled probe. `delta` is
    `latest.actual - prev.actual` (the previous in-window sample) and is `None`
    whenever either side has no numeric reading — never fabricated.
    """
    out: dict[str, Any] = {
        "repo": repo, "kpi_id": kpi_id, "window_days": window_days,
        "samples": 0, "delta": None, "latest": None, "prev": None,
        "consecutive_misses": 0,
    }
    path = _series_path(home)
    if not path.is_file():
        return out
    try:
        encoded = urllib.parse.quote(str(path.resolve()), safe="/")
        conn = sqlite3.connect(f"file:{encoded}?mode=ro", uri=True, timeout=5.0)
    except sqlite3.Error:
        return out
    try:
        head = conn.execute(
            "SELECT MAX(ts) FROM kpi_samples WHERE repo = ? AND kpi_id = ?",
            (repo, kpi_id)).fetchone()
        if not head or not head[0]:
            return out
        try:
            anchor = datetime.fromisoformat(str(head[0]).replace("Z", "+00:00"))
        except ValueError:
            return out
        cutoff = _iso(anchor - timedelta(days=window_days))
        cur = conn.execute(
            "SELECT ts, actual, target, status, duration_ms, error_code"
            " FROM kpi_samples WHERE repo = ? AND kpi_id = ? AND ts >= ?"
            " ORDER BY ts, id", (repo, kpi_id, cutoff))
        pts = [_sample_dict(r) for r in cur.fetchall()]
        out["samples"] = len(pts)
        out["consecutive_misses"] = _trailing_misses(conn, repo, kpi_id)
        if pts:
            out["latest"] = pts[-1]
            if len(pts) > 1:
                out["prev"] = pts[-2]
                la, pa = pts[-1].get("actual"), pts[-2].get("actual")
                if la is not None and pa is not None:
                    out["delta"] = round(float(la) - float(pa), 6)
        return out
    except sqlite3.Error:
        return out
    finally:
        conn.close()


def _persist_outcome(
    home: Path,
    row: ProbeRow,
    dt: datetime,
    *,
    write_history: bool,
    hist_path: Path | None,
    series_conn: sqlite3.Connection | None,
    threshold: int,
    emit_failures: bool = True,
) -> None:
    """History append + series insert + hysteresis-gated immune hook.

    One place so the spec-parse-error early return and the evaluated path apply
    identical persistence semantics. Hysteresis: `immune.record_failure` fires
    only once the trailing `consecutive_misses` reaches `miss_threshold_k`.
    When the series store is unavailable the pre-23A behaviour (emit on every
    failure) is preserved — a broken derivative must not silence alerting.
    """
    if not write_history:
        return
    if hist_path is not None:
        _append_history(hist_path, row)
    if series_conn is not None:
        try:
            row.consecutive_misses = _insert_sample(series_conn, row, dt)
        except sqlite3.Error:
            row.consecutive_misses = threshold if row.status in FAIL_STATUSES else 0
    emit = emit_failures and (series_conn is None or row.consecutive_misses >= threshold)
    if row.status in FAIL_STATUSES and emit:
        _emit_immune(home, row)


# ── the runner ─────────────────────────────────────────────────────────────

def probe_state_path(home: Path | str) -> Path:
    return Path(home) / STATE_REL


def last_probe_run_at(home: Path | str) -> datetime | None:
    """When the probe runner last recorded a run (for cadence gating), or None."""
    p = probe_state_path(home)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return _parse_iso(data.get("last_run_at"))


def _write_probe_state(home: Path, dt: datetime) -> None:
    p = probe_state_path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(p.parent), prefix=p.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump({"last_run_at": _iso(dt)}, fh)
        os.replace(tmp, p)
    except BaseException:
        with suppress(OSError):
            os.unlink(tmp)
        raise


def run_kpi_probes(
    home: Path | str,
    *,
    scope: str | None = None,
    apply: bool = False,
    dry_run: bool = False,
    include_paused: bool = False,
    epsilon: float = DEFAULT_EPSILON,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Evaluate every `KPI-*` probe under `home` and return a measurement report.

    Modes:
      * `dry_run=True`  → evaluate only; zero writes anywhere.
      * default         → append history rows to `var/telemetry/kpi_history.jsonl`.
      * `apply=True`    → history + frontmatter rewrite when value/status moved.
    """
    root = Path(home)
    dt = now or datetime.now(timezone.utc)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    write_history = not dry_run
    write_frontmatter = bool(apply) and not dry_run
    if write_history:
        _write_probe_state(root, dt)

    from holon.graph import loader  # same layer
    repos = loader.select_repos(root, scope=scope)
    rows: list[ProbeRow] = []
    hist_path = root / HISTORY_REL if write_history else None
    series_conn = _series_connect(root) if write_history else None

    try:
        for ns in sorted(repos):
            repo_root = repos[ns]
            for md in _probe_files(repo_root):
                rows.append(_run_one(
                    root, ns, repo_root, md, dt,
                    write_history=write_history, write_frontmatter=write_frontmatter,
                    include_paused=include_paused, epsilon=epsilon,
                    hist_path=hist_path, series_conn=series_conn))
    finally:
        if series_conn is not None:
            series_conn.close()

    # Reaching this line means EVERY probe in scope evaluated — a raise inside
    # `_run_one`/`evaluate` propagates and nothing resolves. A KPI back at `ok`
    # closes its own kpi_* incident rows; a `miss`/`error`/`stale`/`paused`/
    # `unconfigured` row resolves nothing (fail-safe: only positive evidence
    # closes an incident). dry_run wrote nothing, so it resolves nothing.
    if not dry_run:
        _resolve_immune_ok(root, rows)

    counts: dict[str, int] = {}
    for r in rows:
        counts[r.status] = counts.get(r.status, 0) + 1
    return {
        "home": str(root),
        "evaluated_at": _iso(dt),
        "mode": "dry_run" if dry_run else ("apply" if apply else "record"),
        "scope": scope,
        "probes": len(rows),
        "measured": sum(1 for r in rows if r.actual is not None),
        "counts": counts,
        "rows": [r.to_dict() for r in rows],
    }


def _run_one(
    home: Path,
    ns: str,
    repo_root: Path,
    md: Path,
    dt: datetime,
    *,
    write_history: bool,
    write_frontmatter: bool,
    include_paused: bool,
    epsilon: float,
    hist_path: Path | None,
    series_conn: sqlite3.Connection | None = None,
) -> ProbeRow:
    t0 = time.monotonic()
    rel = str(md.relative_to(repo_root)).replace("\\", "/")
    row = ProbeRow(repo=ns, kpi_id=md.stem, path=rel, status="error",
                   measured=_iso(dt))
    try:
        text = md.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        row.error_code, row.error = "EVAL_ERROR", f"unreadable probe file: {exc}"
        row.duration_ms = int((time.monotonic() - t0) * 1000)
        return row
    data, relations, _body = _parse_frontmatter(text)
    row.kpi_id = str(data.get("id") or md.stem).strip()
    # `measures` is a known relation — the loader routes it to `relations`, not `fields`.
    row.detail["measures"] = ",".join(relations.get("measures", []))
    # Phase 23A triad/tier metadata — honest defaults, never fabricated.
    row.detail["tier"] = _kpi_tier(data)
    row.detail["metric_role"] = _metric_role(data)
    state = str(data.get("state") or data.get("status") or "").strip().lower()

    spec_raw = data.get("probe_spec") or data.get("query_or_cmd") or data.get("probe")
    op, target, bound2 = _comparator(data)
    row.target = target if target is not None else bound2
    threshold = _miss_threshold(data)

    if state == "paused" and not include_paused:
        row.status, row.paused = "paused", True
        row.duration_ms = int((time.monotonic() - t0) * 1000)
        return row

    try:
        spec = parse_probe_spec(spec_raw, repo_root=repo_root, home=home)
    except ProbeSpecError as exc:
        row.status = "unconfigured" if exc.code == "MISSING_TARGET" else "error"
        row.error_code, row.error = exc.code, str(exc)
        row.duration_ms = int((time.monotonic() - t0) * 1000)
        _persist_outcome(
            home, row, dt, write_history=write_history, hist_path=hist_path,
            series_conn=series_conn, threshold=threshold,
            emit_failures=state != "paused")
        return row

    try:
        raw_val = evaluate(repo_root, home, spec)
    except ProbeSpecError as exc:
        row.status = "error"
        row.error_code, row.error = exc.code, str(exc)
    else:
        actual = _parse_num(raw_val)
        if actual is None and isinstance(raw_val, bool):
            actual = 1.0 if raw_val else 0.0
        if actual is None:
            row.status = "error"
            row.error_code = "NO_READING"
            row.error = f"non-numeric probe result: {raw_val!r}"
        else:
            row.actual = actual
            passed = _passes(op, actual, target, bound2)
            row.attainment = _attainment(op, actual, target, bound2)
            if passed is None:
                row.status = "unconfigured"
                row.error_code = "MISSING_TARGET"
                row.error = "no numeric kpi_target/comparator"
            else:
                row.status = "ok" if passed else "miss"
    row.paused = state == "paused"
    row.duration_ms = int((time.monotonic() - t0) * 1000)

    # Staleness of the PERSISTED reading (independent of this run's fresh actual):
    # a `kpi_measured_at` older than `stale_after_h` means the stored reading —
    # what `compute_attainment` consumes until `--apply` lands — is expired.
    prev_at = _parse_iso(data.get("kpi_measured_at"))
    window_h = _stale_after_hours(data)
    if prev_at is not None and window_h is not None:
        age_h = (dt - prev_at).total_seconds() / 3600.0
        row.detail["data_age_h"] = round(age_h, 2)
        row.detail["stale_after_h"] = window_h
    persisted_stale = (
        prev_at is not None and window_h is not None
        and (dt - prev_at).total_seconds() / 3600.0 > window_h
    ) or (prev_at is None and _parse_num(data.get("kpi_actual")) is not None)

    # `stale` status: the run could not produce a fresh reading AND the persisted
    # one is expired — the honest state is "aged-out data", not a fresh error,
    # and attainment is voided rather than coasting on the expired reading.
    if row.status == "error" and persisted_stale:
        row.status = "stale"
        row.attainment = None
        row.detail["stale_reason"] = "last reading expired and refresh failed"

    _persist_outcome(
        home, row, dt, write_history=write_history, hist_path=hist_path,
        series_conn=series_conn, threshold=threshold)

    # Frontmatter write: only under apply, never for paused probes, only on real change.
    if write_frontmatter and not row.paused:
        _maybe_apply(md, data, row, dt, epsilon)
    return row


def _maybe_apply(md: Path, data: dict[str, Any], row: ProbeRow,
                 dt: datetime, epsilon: float) -> None:
    """Rewrite `kpi_actual`/`kpi_measured_at`/`kpi_status` when the reading moved."""
    prev_actual = _parse_num(data.get("kpi_actual"))
    prev_status = str(data.get("kpi_status") or "")
    prev_at = _parse_iso(data.get("kpi_measured_at"))
    updates: dict[str, Any] = {}
    if row.actual is not None and row.status in ("ok", "miss"):
        moved = prev_actual is None or abs(prev_actual - row.actual) > epsilon
        if moved or prev_status != row.status or prev_at is None:
            updates["kpi_actual"] = row.actual
            updates["kpi_measured_at"] = row.measured
            updates["kpi_status"] = row.status
    elif row.status in ("miss", "error", "stale", "unconfigured") and prev_status != row.status:
        updates["kpi_status"] = row.status
        updates["kpi_measured_at"] = row.measured
    if updates:
        try:
            row.applied = _update_frontmatter(md, updates)
        except OSError:
            row.applied = False


__all__ = [
    "ProbeRow", "ProbeSpec", "ProbeSpecError", "ERROR_CODES",
    "FAIL_STATUSES", "METRIC_ROLES", "MISS_THRESHOLD_TIER",
    "SERIES_REL", "SERIES_TTL_DAYS", "STALE_AFTER_TIER_H",
    "parse_probe_spec", "evaluate", "run_kpi_probes",
    "last_probe_run_at", "probe_state_path", "get_kpi_trend",
]
