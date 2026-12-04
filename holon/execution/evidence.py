"""Evidence verification: split artifact statuses, verbatim-quote witnesses,
and stitch-time contradiction detection.

Separates worker self-assessment from independent verification (Puppetmaster
ARTIFACT_STATUS) and validates cited source excerpts verbatim against bounded,
symlink-safe workspace files (Aegis codex-reconciliation). Stdlib-only (Law 1).
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Iterable

from holon.capabilities.memory import is_instruction_echo
from holon.core import vocab

MAX_EXCERPT_BYTES = 16_384
MAX_SOURCE_BYTES = 2_097_152
MAX_WITNESSES = 32

_PATH_LINE_RE = re.compile(r"\b([\w./\\-]+\.[A-Za-z][A-Za-z0-9]{0,9}:[0-9]+)\b")
_POS_WORDS = frozenset({"pass", "passed", "ok", "safe", "valid", "verified", "fixed", "present", "clean"})
_NEG_WORDS = frozenset({"fail", "failed", "broken", "unsafe", "invalid", "missing", "unverified", "corrupt"})


def classify_output_status(stage: str, env: dict, *, checks: list[dict] | None = None,
                           verified: bool = False, witness_report: dict | None = None) -> dict:
    """Compute non-overlapping execution, grounding, and support status fields."""
    outcome = str(env.get("outcome") or env.get("verdict") or env.get("decision") or "").lower()
    if outcome in ("failure", "fail", "reject"):
        exec_status = "failed"
    elif outcome == "partial" or env.get("blockers"):
        exec_status = "degraded"
    elif outcome in ("success", "pass", "approve", "plan", "decompose", "mapped", "done", "accept"):
        exec_status = "completed"
    else:
        exec_status = "unknown"

    checks_ok = bool(checks) and all(c.get("ok") for c in checks)
    witness_ok = bool(witness_report and witness_report.get("ok") and witness_report.get("verified_count", 0) > 0)
    witnesses = env.get("witnesses") or []
    if witness_report is not None:
        if witness_ok:
            grounding = "grounded"
        elif witnesses:
            grounding = "ungrounded"
        else:
            grounding = "cited" if (env.get("artifacts") or env.get("writes")) else "ungrounded"
    elif checks_ok:
        grounding = "grounded"
    elif witnesses or env.get("artifacts") or env.get("writes"):
        grounding = "cited"
    else:
        grounding = "ungrounded"
    if verified or checks_ok or (witness_ok and exec_status == "completed"):
        support = "independently_supported"
    elif outcome or env.get("summary") or env.get("findings"):
        # Never allow a worker payload to self-assert independent support.
        support = "worker_asserted"
    else:
        support = "unsupported"

    rating = env.get("worker_self_rating")
    if isinstance(rating, (int, float)) and not isinstance(rating, bool):
        self_rating = max(0.0, min(1.0, float(rating)))
    else:
        self_rating = None

    assert exec_status in vocab.EXECUTION_STATUSES
    assert grounding in vocab.GROUNDING_STATUSES
    assert support in vocab.CLAIM_SUPPORT_STATUSES

    return {
        "stage": stage,
        "execution_status": exec_status,
        "grounding_status": grounding,
        "claim_support_status": support,
        "worker_self_rating": self_rating,
        "witnesses": witness_report,
    }


def durable_admission_allowed(status_info: dict, env: dict) -> bool:
    """Only independently supported, non-failed outputs may promote durable facts/lessons."""
    if status_info.get("execution_status") in ("failed", "degraded"):
        return False
    if env.get("blockers"):
        return False
    return status_info.get("claim_support_status") == "independently_supported"


def memory_admission_allowed(status_info: dict, env: dict) -> bool:
    """The narrower gate `Memory.consolidate` needs: a run that did not fail, degrade,
    contradict itself, or hit blockers may record what it learned.

    `durable_admission_allowed` is stricter on purpose -- only independently supported
    output earns the *reported* durable-admission verdict. But plan, research, shape and
    approve stages have no evidence channel at all (no `[checks]`, no verify stage, and a
    plan envelope carries no `outcome`), so under the strict predicate their learnings could
    NEVER consolidate: measured 2026-12-04, `tests/test_pipeline` lost every lesson a
    planner, executor or verifier wrote. The defect the admission gate exists for is a
    FAILED, PARTIAL or CONTRADICTED run promoting its claims -- worker-asserted success is
    none of those, and an unverified lesson in the employee's own scope is what the
    collective-memory loop is for. Durable-fact promotion stays strict; this gate only
    decides whether the annotation is recorded at all."""
    if status_info.get("execution_status") in ("failed", "degraded"):
        return False
    return not env.get("blockers")


def _read_bounded_slice(root: Path, selector: str) -> str:
    root_resolved = root.resolve(strict=True)
    parts = selector.rsplit(":", 2)
    start = end = None
    path_text = selector
    if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
        path_text, start, end = parts[0], int(parts[1]), int(parts[2])
        if not (1 <= start <= end <= 100_000):
            raise ValueError(f"invalid line window in {selector!r}")
    rel = Path(path_text)
    if rel.is_absolute() or rel.drive or ".." in rel.parts:
        raise ValueError(f"source path escapes workspace: {selector!r}")
    target = root_resolved / rel
    for parent in [target, *target.parents]:
        if parent == root_resolved:
            break
        if parent.is_symlink():
            raise ValueError(f"symlink source rejected: {selector!r}")
    resolved = target.resolve()
    if not resolved.is_relative_to(root_resolved) or not resolved.is_file():
        raise ValueError(f"source missing or outside workspace: {selector!r}")
    if resolved.stat().st_size > MAX_SOURCE_BYTES:
        raise ValueError(f"source exceeds {MAX_SOURCE_BYTES} bytes: {selector!r}")
    raw = resolved.read_bytes()
    if b"\x00" in raw:
        raise ValueError(f"binary source rejected: {selector!r}")
    text = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    if start is not None:
        lines = text.splitlines(keepends=True)
        if start > len(lines):
            raise ValueError(f"line window {start}:{end} outside {path_text} ({len(lines)} lines)")
        text = "".join(lines[start - 1:end])
    if len(text.encode("utf-8")) > MAX_EXCERPT_BYTES:
        raise ValueError(f"excerpt exceeds {MAX_EXCERPT_BYTES} bytes: {selector!r}")
    return text


def verify_witnesses(workdir: str | Path, witnesses: Iterable[dict[str, Any]]) -> dict:
    """Verify every `{source, quote}` witness matches verbatim inside `workdir`."""
    items = list(witnesses or [])
    if len(items) > MAX_WITNESSES:
        return {"ok": False, "verified_count": 0,
                "problems": [f"too many witnesses ({len(items)} > {MAX_WITNESSES})"]}
    root = Path(workdir).expanduser()
    problems: list[str] = []
    verified = 0
    for idx, w in enumerate(items):
        if not isinstance(w, dict):
            problems.append(f"witness[{idx}] must be an object")
            continue
        src = str(w.get("source") or "").strip()
        quote = w.get("quote")
        if not src or not isinstance(quote, str) or not quote.strip():
            problems.append(f"witness[{idx}] missing source or quote")
            continue
        try:
            slice_text = _read_bounded_slice(root, src)
        except (OSError, UnicodeDecodeError, ValueError) as e:
            problems.append(f"witness[{idx}] ({src}): {e}")
            continue
        if quote not in slice_text:
            problems.append(f"witness[{idx}] ({src}): quote not found verbatim in slice")
            continue
        verified += 1
    return {"ok": not problems, "verified_count": verified, "problems": problems}


def detect_contradictions(claims: Iterable[dict[str, Any]]) -> list[dict]:
    """Detect peer claims at the same `path:line` locus with opposite polarity."""
    by_locus: dict[str, list[dict[str, Any]]] = {}
    for c in claims:
        text = str(c.get("text") or "")
        tokens = set(re.findall(r"[a-z0-9_]+", text.lower()))
        pos = bool(tokens & _POS_WORDS)
        neg = bool(tokens & _NEG_WORDS)
        if pos == neg:
            continue  # neutral or ambiguous within single claim
        polarity = "positive" if pos else "negative"
        for locus in _PATH_LINE_RE.findall(text):
            by_locus.setdefault(locus, []).append({**c, "polarity": polarity})
    conflicts: list[dict] = []
    for locus, group in sorted(by_locus.items()):
        pols = {g["polarity"] for g in group}
        if len(pols) > 1:
            conflicts.append({
                "locus": locus,
                "claims": [{"id": g.get("id"), "polarity": g["polarity"], "text": g.get("text")}
                           for g in group],
            })
    return conflicts
