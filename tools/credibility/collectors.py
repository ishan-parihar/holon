"""Collectors: the only path by which a number enters the goal ledger.

A collector reads a public API and returns a :class:`Reading` — the value, the URL it
came from, and the moment it was read. No number is ever typed by hand, and no number
is ever inferred, estimated or back-filled. Law 1 of the engine
(`docs/architecture/the-credibility-engine.md`) is enforced here: a reading that could
not be taken is ``None`` and is reported **unmeasured**, never zero, because a missing
reading that masquerades as a failing one is how a system lies to its operator.

Transport is chosen by what is available on the machine: the ``gh`` CLI when it is
installed and authenticated, else ``urllib`` with a token from ``GITHUB_TOKEN`` /
``GH_TOKEN`` / ``HOLON_GITHUB_TOKEN``. Both read the same public, unauthenticated
endpoints for public data; the search API is the only one that benefits from auth, and
it is what the external-PR metric depends on, so an unauthenticated run of that metric
may be rate-limited and reported unmeasured rather than guessed.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://api.github.com"
USER_AGENT = "holon-credibility-engine/1"


# --------------------------------------------------------------------------- reading


@dataclass
class Reading:
    """One measured value, its provenance, and its timestamp."""

    value: float | int | None
    source: str
    metric: str
    read_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    unit: str = ""
    detail: str = ""

    @property
    def measured(self) -> bool:
        """False only when no collector could reach the surface at all."""
        return self.value is not None


def unmeasured(metric: str, reason: str) -> Reading:
    """A reading that could not be taken. Never zero — zero is a measurement."""
    return Reading(value=None, source="", metric=metric, detail=reason, unit="")


# --------------------------------------------------------------------------- transport


class Transport:
    """`gh api` when present, else urllib. The engine reads; it never writes."""

    def __init__(self, token: str | None = None, gh_bin: str | None = None) -> None:
        self.gh = gh_bin or (shutil.which("gh") if gh_bin is None else gh_bin)
        self.token = token or os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")

    def _urllib(self, path: str, params: dict[str, object] | None) -> tuple[int, object]:
        url = path if path.startswith("http") else f"{API}{path}"
        if params:
            url = f"{url}?{urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})}"
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        if self.token:
            req.add_header("Authorization", f"Bearer {self.token}")
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - public API
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:  # 404 on a repo means the surface is absent
            return exc.code, {}
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
            return 0, {}

    def _gh_argv(self, path: str, params: dict[str, object] | None) -> list[str]:
        """Build the `gh api` argv for a read.

        `-X GET` is not decoration. `gh` answers a call that carries fields with POST
        unless told otherwise, and `POST /search/issues` is a 404 — which reads exactly
        like an unreachable surface. The engine is strictly read-only, so every call it
        makes says so. This one flag cost a live run that reported every criterion
        UNMEASURED, so it is pinned by a test rather than left to memory.
        """
        argv = [self.gh, "api", "-X", "GET", path]
        for key, value in (params or {}).items():
            if value is None:
                continue
            argv += ["-f", f"{key}={value}"]
        return argv

    def get_json(self, path: str, params: dict[str, object] | None = None) -> tuple[int, object]:
        if self.gh:
            argv = self._gh_argv(path, params)
            try:
                proc = subprocess.run(
                    argv, capture_output=True, text=True, timeout=90, check=False
                )
            except (OSError, subprocess.TimeoutExpired):
                return self._urllib(path, params)
            if proc.returncode != 0:
                # gh reports "not found" as a non-zero exit; an absent repo is a finding
                if "HTTP 404" in proc.stderr or "not found" in proc.stderr.lower():
                    return 404, {}
                return 0, {}
            out = proc.stdout.strip()
            return (200, json.loads(out)) if out else (200, {})
        return self._urllib(path, params)


# ------------------------------------------------------------------------- the searches


def _since(days: int) -> str:
    return (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")


class GitHubCollector:
    """The GitHub-facing half of the instrument: standing, and the work that earns it."""

    def __init__(self, owner: str, transport: Transport | None = None) -> None:
        self.owner = owner
        self.t = transport or Transport()

    # -- standing (logged, never a criterion the engine targets) -------------------

    def repo(self, name: str) -> dict:
        status, body = self.t.get_json(f"/repos/{self.owner}/{name}")
        return body if status == 200 else {}

    def stars(self, name: str) -> Reading:
        """Per-repo stars. Logged for the record, deliberately not optimised for."""
        repo = self.repo(name)
        return Reading(
            value=repo.get("stargazers_count"),
            source=f"https://github.com/{self.owner}/{name}",
            metric="github.stars",
            detail=repo.get("description") or "",
        )

    # -- the criterion whose pace is fully in your control -------------------------

    def prs_merged_external(self, days: int = 365) -> Reading:
        """Pull requests *you* authored that were merged in repos *you* do not own.

        This is the engine's centre of gravity: the one open-source credential whose
        pace is set by attention rather than popularity. `-user:<owner>` is what makes
        it honest — without it, a maintainer's own merge traffic would count and the
        metric would be measuring the wrong thing.
        """
        query = (
            f"author:{self.owner} type:pr is:merged "
            f"-user:{self.owner} merged:>={_since(days)}"
        )
        status, body = self.t.get_json(
            "/search/issues", {"q": query, "per_page": 1}
        )
        if status != 200 or not isinstance(body, dict) or "total_count" not in body:
            return unmeasured(
                "github.prs_merged_external_12mo",
                "GitHub search unreachable or rate-limited (auth raises the ceiling)",
            )
        return Reading(
            value=body["total_count"],
            source="https://github.com/search?q=" + urllib.parse.quote(query) + "&type=pullrequests",
            metric="github.prs_merged_external_12mo",
            detail=query,
        )

    def prs_merged_external_list(self, days: int = 365, limit: int = 100) -> list[dict]:
        """The individual PRs behind the count, for the reviewer packet's evidence."""
        query = (
            f"author:{self.owner} type:pr is:merged "
            f"-user:{self.owner} merged:>={_since(days)}"
        )
        items: list[dict] = []
        for page in range(1, 11):
            status, body = self.t.get_json(
                "/search/issues", {"q": query, "per_page": 100, "page": page}
            )
            if status != 200 or not isinstance(body, dict):
                break
            batch = body.get("items") or []
            items.extend(batch)
            if len(items) >= min(body.get("total_count", 0), limit) or not batch:
                break
        return items[:limit]

    # -- the criterion that is an output, never an input ---------------------------

    def external_contributors(self, repo: str, days: int = 365) -> Reading:
        """Unique external authors whose PRs were merged into one repo in the window.

        Counted by *author identity*, not by PR count: the criterion is about how many
        distinct people trusted the project with a merge, which is what the phrase
        "unique external contributors" actually asks.
        """
        query = f"repo:{self.owner}/{repo} type:pr is:merged merged:>={_since(days)}"
        status, body = self.t.get_json("/search/issues", {"q": query, "per_page": 100})
        if status != 200 or not isinstance(body, dict) or "items" not in body:
            return unmeasured(
                "github.external_contributors_12mo",
                "GitHub search unreachable for this repository",
            )
        authors = {
            item["user"]["login"]
            for item in body.get("items", [])
            if item.get("user") and item["user"].get("login") != self.owner
        }
        return Reading(
            value=len(authors),
            source=f"https://github.com/{self.owner}/{repo}/pulls?q=is%3Apr+is%3Amerged",
            metric="github.external_contributors_12mo",
            detail=", ".join(sorted(authors)) or "no external authors merged in window",
        )

    # -- the standing that strangers believe ---------------------------------------

    def dependents(self, repo: str) -> Reading:
        """Dependent repositories and packages.

        GitHub publishes no public count of dependents, and no registry publishes the
        number of dependent *repositories* at all. So the engine does not guess: this is
        a :data:`manual` metric, read by a human off the public dependents page and
        recorded in the goal file with the URL it came from. A number that cannot be
        traced to a page a stranger can open is not admissible (law 1).
        """
        return Reading(
            value=None,
            source=f"https://github.com/{self.owner}/{repo}/network/dependents",
            metric="github.dependents",
            unit="dependent repos",
            detail="manual: read off the public dependents page; recorded in the goal file",
        )


class RegistryCollector:
    """Downloads from the public package registries — the adoption that is real usage."""

    SOURCES = {
        "npm": "https://api.npmjs.org/downloads/point/last-month/{pkg}",
        "pypi": "https://pypistats.org/api/packages/{pkg}/recent",
        "crates": "https://crates.io/api/v1/crates/{pkg}",
    }

    def __init__(self, transport: Transport | None = None) -> None:
        self.t = transport or Transport()

    def monthly_downloads(self, package: str, registry: str = "npm") -> Reading:
        metric = "registry.monthly_downloads"
        url = self.SOURCES.get(registry, "").format(pkg=package)
        if not url:
            return unmeasured(metric, f"unknown registry {registry!r}")
        status, body = self.t.get_json(url)
        if status != 200 or not isinstance(body, dict):
            return unmeasured(metric, f"{registry} API unreachable for {package}")
        # npm answers `{"downloads": N, ...}` — the count is the value itself, not a
        # nested object. Getting this wrong once is how an engine reports a number it
        # never actually read.
        if registry == "npm":
            value = body.get("downloads")
        elif registry == "pypi":
            value = (body.get("data") or {}).get("last_month")
        else:
            value = (body.get("crate") or {}).get("downloads")
        if value is None:
            return unmeasured(metric, f"{registry} returned no download count for {package}")
        return Reading(
            value=value,
            source=url,
            metric=metric,
            unit="downloads/month",
            detail=f"{package} on {registry}",
        )

    def total_monthly_downloads(self, packages: list[tuple[str, str]]) -> Reading:
        """The aggregate across every published package, which is what programs weigh."""
        total, evidence, sources, unmeasured_any = 0, [], [], False
        for name, registry in packages:
            reading = self.monthly_downloads(name, registry)
            if reading.measured:
                total += int(reading.value or 0)
                evidence.append(f"{name}={int(reading.value or 0)}")
                sources.append(reading.source)
            else:
                unmeasured_any = True
        if not sources:
            return unmeasured("registry.monthly_downloads", "no registry reachable")
        return Reading(
            value=total,
            source="; ".join(sources),
            metric="registry.monthly_downloads",
            unit="downloads/month",
            detail=" + ".join(evidence) + (" (some packages unmeasured)" if unmeasured_any else ""),
        )
