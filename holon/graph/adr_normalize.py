"""ADR frontmatter drift detector, waiver validator, and safe normalizer.

Layer: L1 (`holon.graph.adr_normalize`, stdlib-only).

Detects legacy casing drift such as `ID:` / `Title:` / `Status:` (seen in
`docs/decisions/AD-006` and `AD-008`) versus canonical lowercase `id:` / `title:` /
`status:` / `state:` (seen in `AD-001..005,007`), and validates `waiver` +
`waiver_expires` date structure. Read-only unless `fix=True` is explicitly passed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

_KEY_MAP: dict[str, str] = {
    "ID": "id",
    "Title": "title",
    "Status": "status",
    "Date": "date",
    "Description": "description",
    "Binding": "binding",
    "Subject": "subject",
    "Waiver": "waiver",
    "WaiverExpires": "waiver_expires",
    "Waiver_Expires": "waiver_expires",
    "Falsifier": "falsifier",
    "Evidence": "evidence",
    "Decision": "decision",
    "Rationale": "rationale",
    "Kind": "kind",
    "State": "state",
}

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_FM_LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*)(\s*:\s*)(.*)$")


@dataclass(frozen=True)
class AdrCheckResult:
    path: Path
    issues: list[str] = field(default_factory=list)
    normalized_keys: list[tuple[str, str]] = field(default_factory=list)
    fixed: bool = False

    @property
    def ok(self) -> bool:
        return not self.issues

    def to_dict(self) -> dict:
        return {
            "path": str(self.path),
            "ok": self.ok,
            "issues": list(self.issues),
            "normalized_keys": [{"from": a, "to": b} for a, b in self.normalized_keys],
            "fixed": self.fixed,
        }


def split_frontmatter(text: str) -> tuple[str | None, str]:
    """Return `(frontmatter_body, rest)` or `(None, text)` when absent."""
    if not text.startswith("---\n"):
        return None, text
    end = text.find("\n---", 4)
    if end < 0:
        return None, text
    after = end + 4
    if after < len(text) and text[after] == "\n":
        after += 1
    return text[4:end], text[after:]


def _unquote(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ('"', "'"):
        return s[1:-1]
    return s


def parse_waiver_status(fields: dict[str, str], *, today: date | None = None) -> tuple[bool, list[str]]:
    """Validate `waiver` + `waiver_expires` fields.

    Returns `(has_valid_active_waiver, issues)`.
    """
    issues: list[str] = []
    waiver = (fields.get("waiver") or "").strip()
    expires = (fields.get("waiver_expires") or "").strip()
    if not waiver:
        if expires:
            issues.append("waiver_expires is set while waiver is empty")
        return False, issues
    if not expires:
        # Legacy waivers may omit expiry; flag as warning/issue for Phase 3 hygiene.
        issues.append("waiver is set without waiver_expires (YYYY-MM-DD)")
        return True, issues
    if not _DATE_RE.fullmatch(expires):
        issues.append(f"waiver_expires `{expires}` is not YYYY-MM-DD")
        return False, issues
    try:
        exp_date = date.fromisoformat(expires)
    except ValueError:
        issues.append(f"waiver_expires `{expires}` is not a valid calendar date")
        return False, issues
    ref = today or date.today()
    if exp_date < ref:
        issues.append(f"waiver expired on {expires}")
        return False, issues
    return True, issues


def check_adr_file(path: Path, *, fix: bool = False, today: date | None = None) -> AdrCheckResult:
    """Check one ADR markdown file for frontmatter casing drift and waiver hygiene."""
    text = path.read_text(encoding="utf-8", errors="replace")
    fm, body = split_frontmatter(text)
    if fm is None:
        return AdrCheckResult(path=path, issues=["missing YAML frontmatter block"])

    issues: list[str] = []
    renames: list[tuple[str, str]] = []
    new_lines: list[str] = []
    fields: dict[str, str] = {}

    for line in fm.splitlines():
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#"):
            new_lines.append(line)
            continue
        m = _FM_LINE_RE.match(line)
        if not m:
            new_lines.append(line)
            continue
        raw_key, sep, raw_val = m.groups()
        canon_key = _KEY_MAP.get(raw_key, raw_key.lower() if raw_key != raw_key.lower() else raw_key)
        if raw_key != canon_key:
            renames.append((raw_key, canon_key))
            issues.append(f"non-canonical frontmatter key `{raw_key}:` (expected `{canon_key}:`)")
        val = _unquote(raw_val)
        if canon_key == "status" and val and val != val.lower():
            issues.append(f"non-lowercase status `{val}` (expected `{val.lower()}`)")
            val_out = raw_val.replace(val, val.lower(), 1)
            fields[canon_key] = val.lower()
        else:
            val_out = raw_val
            fields[canon_key] = val
        new_lines.append(f"{canon_key}{sep}{val_out}")

    if "status" not in fields and "state" not in fields:
        issues.append("missing `status:` or `state:` field")
    if "id" not in fields:
        issues.append("missing `id:` field")
    if "title" not in fields:
        issues.append("missing `title:` field")

    _, waiver_issues = parse_waiver_status(fields, today=today)
    issues.extend(waiver_issues)

    fixed = False
    if fix and (renames or any("non-lowercase status" in x for x in issues)):
        updated = "---\n" + "\n".join(new_lines) + "\n---\n" + body
        if updated != text:
            path.write_text(updated, encoding="utf-8")
            fixed = True

    return AdrCheckResult(path=path, issues=issues, normalized_keys=renames, fixed=fixed)


def check_adr_dir(directory: Path, *, fix: bool = False, today: date | None = None) -> list[AdrCheckResult]:
    """Scan all `AD-*.md` files in `directory` (read-only unless `fix=True`)."""
    root = Path(directory)
    if not root.is_dir():
        return []
    results: list[AdrCheckResult] = []
    for p in sorted(root.glob("AD-*.md")):
        results.append(check_adr_file(p, fix=fix, today=today))
    return results
