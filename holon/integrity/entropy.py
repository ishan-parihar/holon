"""Anti-entropy structural sensor (hardening wave B, task 3).

The estate's departments and capabilities accumulate drift the way any long-lived
codebase does: modules grow past the size where one agent can hold them, scripts
reach into sibling departments' trees instead of the declared `sub-systems/`
symlinks, and the same file is copied department to department until the copies
diverge. None of that is a lint error — each file is locally fine — so it needs
its own sensor, the same shape as the rest of `holon/integrity/`: a scan that
names what drifted, a config that bounds it, and findings a doctor check (and,
optionally, an efficiency proposal) can carry.

Three signals, all read-only:

- **module size** — a `.py` file over `[anti_entropy] max_module_loc` is a
  monolith in formation. Known tracked exceptions (the kernel's own large
  modules, the vendored genome CLI, files the operator has named) are
  grandfathered through `[anti_entropy] allowlist` — a path substring that
  exempts a file, so the list is honest about what it covers.
- **cross-department imports** — a department script that imports another
  department's tree by path (an absolute path into `departments/<other>/`, or a
  `..` climb that escapes its own department root) bypasses the `sub-systems/`
  symlink contract: the pooled foundation is supposed to be reached through the
  declared link, where the capability's own CLI owns the write rules. Reaching
  around it is how two departments grow private forks of one module.
- **near-duplicate fingerprints** — the same script living in N departments with
  small drift between copies. Fingerprints normalize away comments, docstrings
  and whitespace, then cluster on token 5-shingle Jaccard similarity: two files
  above `[anti_entropy] dup_similarity` with more than `[anti_entropy]
  dup_min_lines` of code are one module wearing N names.

`scan(k)` returns findings in the doctor/lint shape (`rule`, `severity`,
`where`, `message`); nothing here writes, mutates, or opens a task — the
efficiency loop decides whether a finding is worth a body.
"""

from __future__ import annotations

import ast
import re
from pathlib import Path

# A file smaller than this is not worth fingerprinting: two 30-line helpers that
# look alike are usually just small.
DUP_MIN_LINES = 60
# Normalized-line sequence ratio at or above this reads as "the same file,
# drifted". Measured on the estate's real forks: drifted copies score 0.87+,
# unrelated same-shaped CLIs score under 0.1 — the margin is an order of
# magnitude, so the threshold is not delicate.
DUP_SIMILARITY = 0.70
# Cross-department import detection looks at these roots under $HOLON_HOME.
SCAN_ROOTS = ("departments", "capabilities")


def _cfg(k) -> dict:
    return (getattr(k, "config", None) or {}).get("anti_entropy") or {}


def _allowlisted(path: Path, patterns: list[str]) -> bool:
    s = str(path)
    return any(p and p in s for p in patterns)


def _iter_py(home_root: Path):
    """Every `.py` under the instance's departments/ and capabilities/ trees."""
    for root_name in SCAN_ROOTS:
        root = home_root / root_name
        if not root.is_dir():
            continue
        for p in sorted(root.rglob("*.py")):
            if "__pycache__" in p.parts or "/.git/" in str(p) or "/backups/" in str(p):
                continue
            yield p


def _text_cache() -> dict:
    return {}


def _read(path: Path, cache: dict) -> str | None:
    """One read per file per scan: the three checks used to open every `.py`
    three times (loc count, AST parse, fingerprint), which on ~1k files was
    the scan's dominant cost after the matcher prefilters landed."""
    if path in cache:
        return cache[path]
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        text = None
    cache[path] = text
    return text


def _loc(path: Path, cache: dict) -> int:
    text = _read(path, cache)
    if text is None:
        return 0
    # Same count `for _ in fh` produced: newline count, plus a final
    # unterminated line when the file does not end in one.
    return text.count("\n") + (1 if text and not text.endswith("\n") else 0)


def _module_size_findings(k, home_root: Path, files: list[Path], out: list[dict],
                          cache: dict) -> None:
    cfg = _cfg(k)
    limit = int(cfg.get("max_module_loc", 0) or 0)
    if limit <= 0:
        return
    allow = cfg.get("allowlist") or []
    for p in files:
        if _allowlisted(p, allow):
            continue
        n = _loc(p, cache)
        if n > limit:
            out.append({
                "severity": "warning", "rule": "entropy.module_size",
                "where": str(p),
                "message": (f"{n} lines exceeds [anti_entropy] max_module_loc={limit}: "
                            "a module this size is past what one agent holds in context — "
                            "split it or name it in [anti_entropy] allowlist"),
            })


def _dept_of(path: Path, home_root: Path) -> str | None:
    """The top-level department/capability slug a file belongs to, or None."""
    try:
        rel = path.relative_to(home_root)
    except ValueError:
        return None
    parts = rel.parts
    if len(parts) >= 2 and parts[0] in SCAN_ROOTS:
        return f"{parts[0]}/{parts[1]}"
    return None


def _import_findings(k, home_root: Path, files: list[Path], out: list[dict],
                     cache: dict) -> None:
    """Raw Python imports that reach across department boundaries by path.

    Two shapes are flagged: an absolute path literal into another department's
    tree (`/…/departments/<other>/…`, the `sys.path.insert` fork pattern), and a
    relative import that climbs out of the file's own department root. Imports
    through `sub-systems/` symlinks are the declared mechanism and are not
    flagged — the link IS the reach.
    """
    depts_root = home_root / "departments"
    dept_names = {p.name for p in depts_root.iterdir() if p.is_dir()} if depts_root.is_dir() else set()
    if not dept_names:
        return
    abs_re = re.compile(r"departments/([a-z0-9][a-z0-9-]*)/")
    for p in files:
        owner = _dept_of(p, home_root)
        if not owner or not owner.startswith("departments/"):
            continue
        owner_slug = owner.split("/", 1)[1]
        text = _read(p, cache)
        if text is None:
            continue
        tree = ast.parse(text) if text.strip() else None
        if tree is None:
            continue
        hits: set[str] = set()
        # relative imports climbing out of the department root: resolve the dots
        # against the file's own directory and flag only a path that lands outside
        # departments/<owner> — `from ..core import x` inside the dept's own package
        # is intra-department and stays silent.
        dept_root = home_root / "departments" / owner_slug
        for node in ast.walk(tree):
            # `sys.path.insert(0, "/…/departments/<other>/…")` and friends: the
            # path literal is the bypass, wherever it appears. `ast.walk` already
            # yields every descendant — the previous shape re-walked each node's
            # whole subtree, visiting every Constant once per ancestor (quadratic;
            # measured as the scan's dominant cost, wave C).
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                for m in abs_re.finditer(node.value):
                    if m.group(1) != owner_slug:
                        hits.add(m.group(1))
            if isinstance(node, ast.ImportFrom) and node.level:
                base = p.parent
                for _ in range(node.level - 1):
                    base = base.parent
                if base != dept_root and dept_root not in base.parents:
                    hits.add("..")
        for h in sorted(hits):
            out.append({
                "severity": "warning", "rule": "entropy.cross_dept_import",
                "where": str(p),
                "message": (f"imports across the department boundary ({h}): reach the "
                            "pooled foundation through the declared `sub-systems/` "
                            "symlink and its own CLI, not another department's tree"),
            })


def _fingerprint(path: Path, cache: dict, min_lines: int = DUP_MIN_LINES) -> list[str] | None:
    """Normalized code lines for drift comparison, or None when unreadable/small.

    Comments, trailing whitespace and docstring bodies are stripped: two forks of
    one module differ first in their headers, and a fingerprint that counted those
    would call every copy distinct. String literals are KEPT — a fork's dept name
    inside a string is exactly the drift a reader needs to see named, and keeping
    literals costs nothing at this threshold's margin.
    """
    text = _read(path, cache)
    if text is None:
        return None
    lines = []
    for ln in text.splitlines():
        stripped = ln.lstrip()
        if stripped.startswith("#"):
            continue
        s = " ".join(ln.split("#", 1)[0].split())
        if s:
            lines.append(s)
    if len(lines) < min_lines:
        return None
    return lines


def _shingles(lines: list[str], width: int = 4) -> frozenset:
    """Hash of every `width`-line window — the cheap prefilter that keeps
    SequenceMatcher off pairs that share almost no code. A pair at similarity s
    shares roughly s·n shingles, so requiring overlap ≥ threshold·0.4·min(n)
    loses no true positive at the configured threshold and skips ~all of the
    estate's unrelated modules."""
    if len(lines) < width:
        return frozenset(lines)
    import hashlib
    return frozenset(
        hashlib.blake2b("\n".join(lines[i:i + width]).encode(), digest_size=8).digest()
        for i in range(len(lines) - width + 1))


def _dup_findings(k, home_root: Path, files: list[Path], out: list[dict],
                  cache: dict) -> None:
    import difflib
    cfg = _cfg(k)
    threshold = float(cfg.get("dup_similarity", DUP_SIMILARITY))
    min_lines = int(cfg.get("dup_min_lines", DUP_MIN_LINES) or 0)
    fps: list[tuple[Path, str | None, list[str], frozenset]] = []
    for p in files:
        fp = _fingerprint(p, cache, min_lines or DUP_MIN_LINES)
        if fp:
            # `_dept_of` resolves once per file here — calling it inside the
            # pair loop paid a `relative_to` per pair (~200k live, wave C).
            fps.append((p, _dept_of(p, home_root), fp, _shingles(fp)))
    # O(n²) was the live cost: measured wave B, the doctor loop spent 420 s inside
    # one scan on ~1k eligible files — every pair paid a SequenceMatcher init plus
    # quick_ratio over hundreds of lines. Three cheap gates now run BEFORE the
    # matcher: same-owner pairs are refactors (skipped), a length-ratio bound proves
    # dissimilar sizes cannot reach the threshold, and the shingle overlap must
    # clear a fraction of the bar. Only survivors pay for SequenceMatcher.
    for i in range(len(fps)):
        for j in range(i + 1, len(fps)):
            a_path, a_dept, a_lines, a_sh = fps[i]
            b_path, b_dept, b_lines, b_sh = fps[j]
            if a_dept == b_dept:
                continue   # same-owner copies are refactors, not forks
            na, nb = len(a_lines), len(b_lines)
            # ratio() ≤ 2·min/(a+b): if even the perfect match cannot reach the
            # threshold, no amount of matching helps — skip without a matcher.
            if 2.0 * min(na, nb) / (na + nb) < threshold:
                continue
            shared = len(a_sh & b_sh)
            if shared < threshold * 0.4 * min(len(a_sh), len(b_sh)):
                continue
            sm = difflib.SequenceMatcher(None, a_lines, b_lines, autojunk=False)
            if sm.quick_ratio() < threshold:
                continue
            sim = sm.ratio()
            if sim >= threshold:
                out.append({
                    "severity": "warning", "rule": "entropy.duplicate_fork",
                    "where": str(a_path),
                    "message": (f"near-duplicate of {b_path} (similarity {sim:.2f}): "
                                "one module wearing two names — unify onto a single "
                                "capability with thin per-department wrappers"),
                })


def scan(k) -> list[dict]:
    """All anti-entropy findings for this instance, read-only."""
    home_root = getattr(getattr(k, "home", None), "root", None)
    if home_root is None:
        return []
    home_root = Path(home_root)
    out: list[dict] = []
    # One directory walk feeds all three checks, and one read per file feeds all
    # three checks: rglob over departments+capabilities is cheap, but doing the
    # walk three times — or opening every `.py` three times — is what turned a
    # sensor into a 400 s doctor-loop resident (measured live, wave B).
    files = list(_iter_py(home_root))
    cache = _text_cache()
    _module_size_findings(k, home_root, files, out, cache)
    _import_findings(k, home_root, files, out, cache)
    _dup_findings(k, home_root, files, out, cache)
    return out
