"""The readiness pass: the surface a stranger lands on, audited repository by repository.

This is the engine's *second* centre of gravity and the reason distribution is refused
before it runs. Attention is expensive and spent in hours; a repository that a visitor
cannot build, cannot understand or cannot contribute to converts none of it. So before
any post is written, this pass answers one question per repository: **could a competent
stranger act in this project inside one evening?**

Everything it checks is read from the GitHub API — no cloning, no checkout, no local
state, which is what makes the pass idempotent and safe to run weekly across every
public repository.

The pass is deliberately a *floor*, not a target. Passing means the door is open; it
says nothing about whether anyone walks through it. Only the flagship gets the funnel.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from collectors import GitHubCollector

# The surface that decides whether a visitor becomes a user. The order is the order a
# stranger encounters them in, and it is the order the report is rendered in.
SURFACE = [
    ("license", "LICENSE", "an OSI licence is table stakes for any downstream program"),
    ("readme", "README.md", "what this is, what it does, how to run it"),
    ("contributing", "CONTRIBUTING.md", "the contributor contract: build, test, be credited"),
    ("conduct", "CODE_OF_CONDUCT.md", "a maintainer who cannot be reported to loses contributors"),
    ("security", "SECURITY.md", "how to report a vulnerability privately"),
    ("issue_template", ".github/ISSUE_TEMPLATE", "the intake form the funnel reads"),
    ("pr_template", ".github/PULL_REQUEST_TEMPLATE", "what a submission must carry"),
    ("genome", "genome.toml", "the project's own order, so a contribution has an owner to amend"),
    ("topics", "topics", "how a stranger searching finds it at all"),
    ("good_first_issue", 'label:"good first issue"', "the funnel's entry tag for a routed fix"),
]

WEIGHTS = {
    "license": 3,
    "readme": 3,
    "contributing": 2,
    "conduct": 1,
    "security": 1,
    "issue_template": 1,
    "pr_template": 1,
    "genome": 1,
    "topics": 1,
    "good_first_issue": 1,
}


@dataclass
class RepoReadiness:
    name: str
    present: dict[str, bool] = field(default_factory=dict)
    notes: dict[str, str] = field(default_factory=dict)
    stars: int = 0
    error: str = ""

    # -- the two questions the rest of the engine asks -----------------------------

    @property
    def passed(self) -> bool:
        """The floor: the four that make contribution *possible* in one evening."""
        return all(self.present.get(k) for k in ("license", "readme", "contributing", "genome"))

    @property
    def score(self) -> int:
        """Weighted, so the fix list is ordered by what opens the most doors."""
        return sum(w for k, w in WEIGHTS.items() if self.present.get(k))

    @property
    def missing(self) -> list[str]:
        return [key for key, _path, _why in SURFACE if not self.present.get(key)]

    def fix_list(self) -> list[str]:
        """What to do, most valuable first, as the command or file that closes each gap."""
        order = sorted(WEIGHTS, key=lambda k: -WEIGHTS[k])
        return [
            f"{k}: {self.notes.get(k, 'add it')}"
            for k in order
            if not self.present.get(k)
        ]

    def passes(self, key: str) -> bool:
        return bool(self.present.get(key))


def _path_exists(gh: GitHubCollector, repo: str, path: str) -> bool:
    """Does this repository carry this path?

    **A conventional name must not read as absent.** GitHub's own convention for a pull
    request template is `.github/PULL_REQUEST_TEMPLATE.md`; the surface list names the
    bare `.github/PULL_REQUEST_TEMPLATE`, because that is also the directory form. Asking
    the API for the bare path alone therefore reported a correctly-configured repository
    as missing — measured 2026-11-12 on the flagship: 14/15 with every file present, and
    `pr_template` the only gap, because the file was named the way GitHub documents it.

    So the variants are tried, in order, and the first hit wins: the path as given, then
    the common extensions. The `license` surface already does exactly this for `LICENSE`
    and `LICENSE.md`; this makes the rule uniform rather than a special case.

    GitHub answers a *file* request for a missing path with 404, and a directory request
    for a missing path with 404 too — but `ISSUE_TEMPLATE` is a directory and its absence
    must not read as a defect in the transport.
    """
    for candidate in (path, f"{path}.md", f"{path}.yml", f"{path}.yaml"):
        status, _ = gh.t.get_json(f"/repos/{gh.owner}/{repo}/contents/{candidate}")
        if status == 200:
            return True
    return False


def audit_repo(gh: GitHubCollector, name: str) -> RepoReadiness:
    """One repository's surface, read entirely from the API."""
    result = RepoReadiness(name=name)
    meta = gh.repo(name)
    if not meta:
        result.error = "repository unreachable or private"
        for key, _label, _why in SURFACE:
            result.present[key] = False
        return result
    result.stars = meta.get("stargazers_count", 0)
    for key, path, why in SURFACE:
        if key == "topics":
            topics = meta.get("topics") or []
            result.present[key] = len(topics) >= 3
            result.notes[key] = (
                "add at least three topics"
                if not result.present[key]
                else f"{len(topics)} topics"
            )
            continue
        if key == "good_first_issue":
            # THE ISSUE, NOT THE LABEL.
            #
            # The check used to count open issues carrying the label, which a placeholder
            # satisfies. The surface exists for one reason — "the funnel's entry tag for a
            # routed fix" — and the funnel's own protocol says what a routed fix carries: the
            # reproduction, the file to change, and the test that must pass. So the check reads
            # the issue and requires those three, so a repository cannot pass the floor by
            # labelling an empty issue and so the label means what it says.
            query = f'repo:{gh.owner}/{name} is:issue is:open label:"good first issue"'
            status, body = gh.t.get_json("/search/issues", {"q": query, "per_page": 5})
            items = body.get("items", []) if status == 200 and isinstance(body, dict) else []
            routed = 0
            for it in items:
                text = (it.get("body") or "").lower()
                if all(w in text for w in ("reproduc", "file", "test")):
                    routed += 1
            result.present[key] = bool(routed)
            result.notes[key] = (
                f"{routed} routed" if routed else
                "label an issue 'good first issue' that names the reproduction, the file to "
                "change, and the test that must pass"
            )
            continue
        if key == "license":
            # GitHub's metadata is authoritative for licence presence: the file itself
            # may be `LICENSE`, `LICENSE.md`, `LICENSE-APACHE` or `COPYING`, and a
            # contents lookup would 404 on a repository that is plainly licensed. Ask
            # the API what it detected rather than guessing at a filename.
            licence = meta.get("license") or {}
            spdx = (licence.get("spdx_id") or "") if isinstance(licence, dict) else ""
            if _path_exists(gh, name, "LICENSE") or _path_exists(gh, name, "LICENSE.md") or spdx:
                result.present[key] = True
                result.notes[key] = f"present ({spdx or 'LICENSE file'})"
                continue
            result.present[key] = False
            result.notes[key] = why
            continue
        found = _path_exists(gh, name, path)
        result.present[key] = found
        result.notes[key] = why if not found else "present"
    return result


def audit_all(gh: GitHubCollector, repos: list[str], flagship: str = "") -> list[RepoReadiness]:
    """Every public repository, idempotently. The flagship is marked for the funnel."""
    return [audit_repo(gh, r) for r in repos]


def report(results: list[RepoReadiness], flagship: str = "") -> str:
    """The readiness matrix and the ordered fix list — what distribution waits for."""
    passed = [r for r in results if r.passed]
    failed = [r for r in results if not r.passed]
    lines = [
        "# readiness pass",
        "",
        f"- repositories audited: **{len(results)}**",
        f"- passed the floor: **{len(passed)}** · failed: **{len(failed)}**",
        f"- flagship for the funnel: `{flagship or '— not set (law 4)'}`",
        "",
        "| repository | stars | floor | score | missing |",
        "|---|---|---|---|---|",
    ]
    for r in sorted(results, key=lambda r: (-r.passed, -r.stars)):
        missing = ", ".join(r.missing) if r.missing else "—"
        floor = "pass" if r.passed else "FAIL"
        star = "★" if r.name == flagship else ""
        lines.append(
            f"| {star}`{r.name}` | {r.stars} | {floor} | {r.score}/{sum(WEIGHTS.values())} | {missing} |"
        )
    lines += ["", "## Fix list — ordered by what opens the most doors", ""]
    for r in sorted(failed, key=lambda r: r.score):
        lines += [f"### `{r.name}`", ""]
        for item in r.fix_list()[:6]:
            lines.append(f"- {item}")
        lines.append("")
    if not failed:
        lines += ["_Every repository passes the floor._", ""]
    lines += [
        "The floor is: **license + readme + contributing + genome**. Until it passes, the "
        "distribution layer refuses to spend attention on the repository (law 3).",
        "",
    ]
    return "\n".join(lines)
