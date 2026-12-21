"""Unified Secret, `.env`, and Sensitive-File Core (`holon.core.secrets`).

Layer: L0 (stdlib-only, zero upward imports).

Single source of truth shared across `topology`, `topology_scaffold`, `git_sync`, `janitor`,
`admit`, `memory`, `incidents`, `lint`, `board`, `brief`, and `adapters/instance/gitignore`.
Mirrors upstream `project-genome` `2026.12.20-1` `SENSITIVE_*` constants verbatim so `E310`
(tracked/staged/unignored sensitive files) and `E315` (compile inline refusal) never drift.
"""

from __future__ import annotations

import fnmatch
import re
import subprocess
from pathlib import Path
from typing import Iterable

# Exact verbatim parity with upstream project-genome 2026.12.20-1.
SENSITIVE_LOCAL_ALLOWED: tuple[str, ...] = (".env", ".env.*")
SENSITIVE_EXAMPLE_EXEMPT: tuple[str, ...] = (".env.example", ".env.sample", ".env.template")
SENSITIVE_DICT_PATTERNS: tuple[str, ...] = (
    "*.key", "*.pem", "*.p12", "*.pfx", "*.jks", "*.keystore",
    "*.token", "credentials*.json", "service-account*.json",
    "id_rsa", "id_ed25519", "id_ecdsa", "*.secret", "*.secret.*",
    "web_auth.json", "telegram*.json", ".netrc",
)
SENSITIVE_DIR_SEGMENTS: tuple[str, ...] = ("secrets",)

GITIGNORE_SECURITY_BEGIN = "# holon sensitive & local secrets (begin)"
GITIGNORE_SECURITY_END = "# holon sensitive & local secrets (end)"
_EXTRA_GITIGNORE_NOISE: tuple[str, ...] = ("*.swp", "*.swo", "*.log", "*.lock", "*.zstd")


def _build_gitignore_security_block() -> str:
    lines = [GITIGNORE_SECURITY_BEGIN]
    lines.extend(SENSITIVE_LOCAL_ALLOWED)
    for pat in SENSITIVE_EXAMPLE_EXEMPT:
        lines.append(f"!{pat}")
    lines.extend(SENSITIVE_DICT_PATTERNS)
    for seg in SENSITIVE_DIR_SEGMENTS:
        lines.append(f"{seg}/")
    lines.extend(_EXTRA_GITIGNORE_NOISE)
    lines.append(GITIGNORE_SECURITY_END)
    return "\n".join(lines) + "\n"


CANONICAL_GITIGNORE_SECURITY_BLOCK: str = _build_gitignore_security_block()


def upsert_gitignore_security_block(text: str) -> str:
    """Insert or replace `CANONICAL_GITIGNORE_SECURITY_BLOCK` idempotently."""
    block = CANONICAL_GITIGNORE_SECURITY_BLOCK.rstrip("\n")
    if GITIGNORE_SECURITY_BEGIN in text and GITIGNORE_SECURITY_END in text:
        pat = re.compile(
            re.escape(GITIGNORE_SECURITY_BEGIN) + r".*?" + re.escape(GITIGNORE_SECURITY_END),
            re.DOTALL,
        )
        return pat.sub(block, text, count=1)
    sep = "" if (not text or text.endswith("\n")) else "\n"
    lead = "\n" if text.strip() else ""
    return f"{text}{sep}{lead}{block}\n"


def _norm_rel(rel_path: str) -> str:
    """Normalize a repo-relative POSIX path without ever stripping dotfile leading dots."""
    norm = str(rel_path or "").replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.lstrip("/")


def is_exempt_env_example(rel_path: str, *, extra_exempt: Iterable[str] = ()) -> bool:
    """True if the basename is an allowed example template (`.env.example`, etc.)."""
    norm = _norm_rel(rel_path)
    if not norm:
        return False
    base_cf = norm.rsplit("/", 1)[-1].casefold()
    exempt = {x.casefold() for x in SENSITIVE_EXAMPLE_EXEMPT}
    for item in extra_exempt:
        if isinstance(item, str) and item.strip():
            exempt.add(item.strip().casefold())
    return base_cf in exempt


def is_sensitive_path(
    rel_path: str,
    *,
    extra_patterns: Iterable[str] = (),
    extra_exempt: Iterable[str] = (),
) -> tuple[bool, str]:
    """Return `(is_sensitive, reason)` for a repo-relative path (never strips dotfile dots)."""
    norm = _norm_rel(rel_path)
    if not norm:
        return False, ""
    parts = [p for p in norm.split("/") if p]
    if not parts:
        return False, ""
    if is_exempt_env_example(norm, extra_exempt=extra_exempt):
        return False, ""
    for seg in parts[:-1]:
        if seg.casefold() in SENSITIVE_DIR_SEGMENTS:
            return True, f"inside `{seg}/`"
    base_cf = parts[-1].casefold()
    for pat in SENSITIVE_LOCAL_ALLOWED:
        if fnmatch.fnmatch(base_cf, pat.casefold()):
            return True, f"matches `{pat}`"
    for pat in SENSITIVE_DICT_PATTERNS:
        if fnmatch.fnmatch(base_cf, pat.casefold()):
            return True, f"matches `{pat}`"
    for pat in extra_patterns:
        if isinstance(pat, str) and pat.strip() and fnmatch.fnmatch(base_cf, pat.strip().casefold()):
            return True, f"matches `{pat.strip()}`"
    return False, ""


# Compiled filename regex exported for backwards compatibility with `topology.SECRET_FILENAME_RE`.
_EXEMPT_NEG_LOOKAHEAD = "|".join(re.escape(x) for x in SENSITIVE_EXAMPLE_EXEMPT)
_DICT_FN_ALTS = [
    re.sub(r"\\Z$", "", fnmatch.translate(p))
    for p in (*SENSITIVE_LOCAL_ALLOWED, *SENSITIVE_DICT_PATTERNS)
]
SECRET_FILENAME_RE = re.compile(
    rf"(?i)(?:^|/)(?!({_EXEMPT_NEG_LOOKAHEAD})$)(?:secrets/.*|(?:{'|'.join(_DICT_FN_ALTS)})$)",
)


# ── Content patterns (unified across memory, incidents, admit, git_sync, janitor) ───────────
# Ordered so specific token shapes redact before generic `assigned_secret`.
SECRET_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key", re.compile(
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S)),
    ("url_password", re.compile(
        r"(?P<head>[A-Za-z][A-Za-z0-9+.-]*://[^/\s:@/]+:)"
        r"(?P<pw>(?!\[REDACTED:[^\]]+\]@)[^/\s@]+)(?=@)")),
    ("bearer", re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{12,}")),
    ("aws_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{16,}|github_pat_[A-Za-z0-9_]{16,})\b")),
    ("gitlab_token", re.compile(r"\bglpat-[A-Za-z0-9_-]{16,}\b")),
    ("notion_token", re.compile(r"\bntn_[A-Za-z0-9_-]{16,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("bot_token", re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{35}\b")),
    ("api_key", re.compile(r"\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}\b")),
    ("assigned_secret", re.compile(
        r"(?i)\b(api[_-]?key|secret|token|password|passwd|pwd)\b(\s*[:=]\s*)"
        r"(?!['\"]?(?:\$|//|\{|\[REDACTED:)|['\"]?[\w./-]*\.[A-Za-z]{1,6}(?=[\s,)\].;\"']|$))\S{6,}")),
)

# Line-scoped patterns used by `admit.py` (catches opening BEGIN PRIVATE KEY line on its own).
SECRET_LINE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    *(pair for pair in SECRET_PATTERNS if pair[0] != "private_key"),
)

# Broad content regex for fast boolean scans (`git_sync`, `janitor`, `topology.SECRET_CONTENT_RE`).
SECRET_CONTENT_RE = re.compile(
    r"Bearer\s+[A-Za-z0-9._~+/=-]{20,}"
    r"|\b(?:sk|pk|rk|ghp|gho|ghu|ghs|ghr|glpat|xox[baprs]|ntn)[-_][A-Za-z0-9_-]{16,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{16,}"
    r"|\bAIza[0-9A-Za-z_-]{35}\b"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\b\d{8,10}:[A-Za-z0-9_-]{35}\b"
)


def secret_violation(text: str) -> str | None:
    """Return the first credential-shape kind found in `text`, or None."""
    for kind, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            return kind
    return None


# Tighter file-alert matcher for `git_sync`/`janitor` ONLY.
# Keeps all 11 specific token-shape regexes verbatim and never weakens `SECRET_PATTERNS`,
# `admit.py`, or `memory.py`'s `redact_secrets` `[REDACTED:...]` idempotency.
_FILE_ALERT_ASSIGNED_SECRET_RE = re.compile(
    r"(?i)\b(api[_-]?key|secret|token|password|passwd|pwd)\b(\s*[:=]\s*)"
    r"(?!['\"]?(?:\$|//|\{|\[REDACTED:|<|%|\(|@)"
    r"|''(?=\s|$|[,;)\]])|\"\"(?=\s|$|[,;)\]])"
    r"|['\"]?(?:None|null|true|false|required|optional|missing|empty|unset|"
    r"redacted|placeholder|example|changeme|default|inherit|env|stdin|prompt|"
    r"keychain|keyring|vault|masked|invalid|expired|present|configured|enabled|"
    r"disabled|rotated|revoked|unknown|stored|provided|accepted|denied|refused|"
    r"passed|failed|set|none|todo|tbd|n/a|replace(?:[_-][a-z0-9]+)*|your(?:[_-][a-z0-9]+)*)"
    r"(?=[\s,)\].;\"'`!]|$)"
    r"|(?:os\.(?:environ|getenv)|getenv|process\.env|self\.|args\.|cfg\.|config\.|"
    r"params\.|req\.|data\.|row\.|item\.|entry\.|obj\.|settings\.|headers\.|env\.|"
    r"str\(|len\(|bool\(|isinstance\(|getattr\(|dict\(|list\(|Path\(|re\.compile\()"
    # A bare call expression (`token = bot_token()`, `token = token.strip().upper()`)
    # assigns a reference, never a literal — Wave-2 residual sweep, 9 of 15 hits.
    r"|['\"]?(?:[A-Za-z_]\w*\.)*[A-Za-z_]\w*\s*\("
    # Python keywords are never credential literals (`if not token: return False`).
    r"|['\"]?(?:return|import|except|finally|global|nonlocal|lambda|assert|continue)"
    r"(?=[\s,)\].;\"'`!]|$)"
    r"|['\"]?[\w./-]*\.[A-Za-z]{1,6}(?=[\s,)\].;\"']|$))"
    r"([^\s,;)\]]{6,})"
)


def scan_text_for_secrets(text: str) -> list[str]:
    """Return unique credential-shape kinds found in `text` (preserving declaration order)."""
    hits: list[str] = []
    for kind, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            hits.append(kind)
    return hits


def scan_text_for_secret_alerts(text: str) -> list[str]:
    """File-alert scan for `git_sync`/`janitor` with lower false-positive `assigned_secret`.

    All 11 specific credential-shape regexes run identically to `scan_text_for_secrets`; only
    the generic `assigned_secret` fallback skips obvious code/prose references (`os.environ`,
    `getenv`, `None`, `""`, `<placeholder>`, `self.`, `args.`, `token: required`).
    """
    hits: list[str] = []
    for kind, pattern in SECRET_PATTERNS:
        if kind == "assigned_secret":
            if _FILE_ALERT_ASSIGNED_SECRET_RE.search(text):
                hits.append(kind)
        elif pattern.search(text):
            hits.append(kind)
    return hits


def redact_secrets(text: str) -> str:
    """Redact credential-shaped substrings deterministically to `[REDACTED:<kind>]`.

    Idempotent: running `redact_secrets(redact_secrets(x))` yields the same string and
    passes `secret_violation(...) is None`. Never raises and never drops surrounding text.
    """
    out = str(text or "")
    for kind, pattern in SECRET_PATTERNS:
        if kind == "url_password":
            out = pattern.sub(lambda m: f"{m.group('head')}[REDACTED:password]", out)
        elif kind == "assigned_secret":
            out = pattern.sub(lambda m: f"{m.group(1)}{m.group(2)}[REDACTED:secret]", out)
        else:
            out = pattern.sub(f"[REDACTED:{kind}]", out)
    return out


# ── Git-backed E310 sensitive-file scanner ──────────────────────────────────────────────────
def _git_lines(repo: Path, *argv: str) -> tuple[int, list[str]]:
    try:
        r = subprocess.run(
            ["git", *argv],
            cwd=repo,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except (OSError, subprocess.SubprocessError):
        return 1, []
    return r.returncode, [ln for ln in r.stdout.splitlines() if ln]


def scan_repo_sensitive_files(
    repo: Path | str,
    *,
    extra_patterns: Iterable[str] = (),
    extra_exempt: Iterable[str] = (),
) -> list[dict[str, str]]:
    """Detect tracked, staged, or unignored `.env`/sensitive-dictionary files (`E310` parity).

    Returns list of `{path, status, reason}` dicts (`status` in `tracked|staged|unignored`).
    Never opens or reads the contents of matched sensitive files.
    """
    root = Path(repo)
    if not (root / ".git").exists():
        return []
    findings: dict[str, dict[str, str]] = {}

    rc, tracked = _git_lines(root, "ls-files")
    if rc == 0:
        for rel in tracked:
            hit, reason = is_sensitive_path(rel, extra_patterns=extra_patterns, extra_exempt=extra_exempt)
            if hit:
                findings[rel] = {"path": rel, "status": "tracked", "reason": reason}

    rc, staged = _git_lines(root, "diff", "--cached", "--name-only")
    if rc == 0:
        for rel in staged:
            hit, reason = is_sensitive_path(rel, extra_patterns=extra_patterns, extra_exempt=extra_exempt)
            if hit and rel not in findings:
                findings[rel] = {"path": rel, "status": "staged", "reason": reason}

    # Unignored untracked files (git already excludes properly gitignored `.env` files!).
    rc, untracked = _git_lines(root, "ls-files", "--others", "--exclude-standard")
    if rc == 0:
        for rel in untracked:
            hit, reason = is_sensitive_path(rel, extra_patterns=extra_patterns, extra_exempt=extra_exempt)
            if hit and rel not in findings:
                findings[rel] = {"path": rel, "status": "unignored", "reason": reason}

    return [findings[k] for k in sorted(findings)]


__all__ = [
    "CANONICAL_GITIGNORE_SECURITY_BLOCK",
    "GITIGNORE_SECURITY_BEGIN",
    "GITIGNORE_SECURITY_END",
    "SECRET_CONTENT_RE",
    "SECRET_FILENAME_RE",
    "SECRET_LINE_PATTERNS",
    "SECRET_PATTERNS",
    "SENSITIVE_DICT_PATTERNS",
    "SENSITIVE_DIR_SEGMENTS",
    "SENSITIVE_EXAMPLE_EXEMPT",
    "SENSITIVE_LOCAL_ALLOWED",
    "is_exempt_env_example",
    "is_sensitive_path",
    "redact_secrets",
    "scan_repo_sensitive_files",
    "scan_text_for_secret_alerts",
    "scan_text_for_secrets",
    "secret_violation",
    "upsert_gitignore_security_block",
]
