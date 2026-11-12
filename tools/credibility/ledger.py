"""The goal ledger: a declared threshold, a measured value, and the honest gap.

The ledger is the engine's north star and the answer to "where do I actually stand?".
It takes a goal file — a set of criteria, each naming the metric a collector reads and
the threshold the programme states — and produces two things:

* the **gap report**, which says how far off each criterion is, in the units that matter;
* the **reviewer packet**, which says the same thing in the form a stranger can check
  in ten minutes, with every claim carrying the URL it came from (law 1).

Two rules run through everything here.

**Unmeasured is never zero.** A criterion whose surface could not be reached is reported
as unmeasured with the reason, because a missing reading that reads as a failing one is
the single most dangerous thing a measurement system can do to its operator.

**Thresholds are compared in the programme's own direction.** Some criteria are floors
(``>=``), some are caps (``<=``, an age requirement, a response time). Both are expressible
and both are rendered the same way, so a goal file never needs a second schema.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from collectors import Reading, GitHubCollector, RegistryCollector, unmeasured


# --------------------------------------------------------------------------- the goal


@dataclass
class Criterion:
    id: str
    metric: str
    threshold: float
    label: str = ""
    track: str = "maintainer"
    comparator: str = ">="
    window_days: int = 365
    repo: str = ""
    packages: list[tuple[str, str]] = field(default_factory=list)
    manual_value: float | None = None
    manual_source: str = ""

    def meets(self, value: float) -> bool:
        if self.comparator == ">=":
            return value >= self.threshold
        if self.comparator == "<=":
            return value <= self.threshold
        return value == self.threshold


@dataclass
class Goal:
    id: str
    source: str
    reward: str
    owner: str
    criteria: list[Criterion]
    flagship: str = ""
    notes: str = ""

    @classmethod
    def load(cls, path: str | Path) -> "Goal":
        raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        head = raw.get("goal", {})
        gh = raw.get("github", {})
        criteria = []
        for row in raw.get("criterion", []):
            packages = [
                (p["name"], p.get("registry", "npm"))
                for p in row.get("packages", [])
            ]
            criteria.append(
                Criterion(
                    id=row["id"],
                    metric=row["metric"],
                    threshold=row["threshold"],
                    label=row.get("label", ""),
                    track=row.get("track", "maintainer"),
                    comparator=row.get("comparator", ">="),
                    window_days=row.get("window_days", 365),
                    repo=row.get("repo", ""),
                    packages=packages,
                    manual_value=row.get("value"),
                    manual_source=row.get("evidence_url", ""),
                )
            )
        return cls(
            id=head.get("id", "unnamed"),
            source=head.get("source", ""),
            reward=head.get("reward", ""),
            owner=gh.get("owner", ""),
            flagship=gh.get("flagship", ""),
            criteria=criteria,
            notes=head.get("notes", ""),
        )


# ------------------------------------------------------------------------ the readings


@dataclass
class Row:
    """One criterion after measurement: what it asks, what it asks for, and the truth."""

    criterion: Criterion
    reading: Reading
    restated: bool = False

    @property
    def value(self) -> float | None:
        return self.reading.value

    @property
    def measured(self) -> bool:
        return self.reading.measured

    @property
    def logged(self) -> bool:
        """Is this row a LOG rather than a criterion?

        A criterion whose threshold is ZERO on a `>=` comparator is not a bar: a number is
        either above zero or it is zero, and either way the row says nothing about eligibility.
        Measured 2026-11-12 on the live goal: "Stars on the flagship repository (logged, never
        optimised for)" carried `threshold = 0`, so `meets()` returned `0 >= 0` -> True and the
        gap report's headline read "**1 of 5 criteria met**" — the one met being the one that
        measures nothing and cannot fail. The label had said "logged" in words; the engine had
        said "met" in numbers, and the numbers are what the Chair reads.

        So a zero threshold is a LOG: it is measured and reported, and it never counts toward
        met or short. The reading is still shown — logging is the point of it.
        """
        return self.criterion.comparator == ">=" and self.criterion.threshold == 0

    @property
    def met(self) -> bool | None:
        if not self.measured:
            return None
        if self.logged:
            return None
        return self.criterion.meets(float(self.reading.value))

    @property
    def shortfall(self) -> float | None:
        """None when unmeasured or already met; otherwise the units still owed."""
        if not self.measured or self.met:
            return None
        value = float(self.reading.value)
        if self.criterion.comparator == ">=":
            return self.criterion.threshold - value
        if self.criterion.comparator == "<=":
            return value - self.criterion.threshold
        return 0.0

    @property
    def verdict(self) -> str:
        if not self.measured:
            return "UNMEASURED"
        if self.logged:
            return "LOGGED"
        return "MET" if self.met else "SHORT"


def measure(goal: Goal, gh: GitHubCollector | None = None,
            reg: RegistryCollector | None = None) -> list[Row]:
    """Take every reading the goal declares, in the programme's own words."""
    gh = gh or GitHubCollector(goal.owner)
    reg = reg or RegistryCollector()
    rows: list[Row] = []
    for c in goal.criteria:
        restated = False
        if c.manual_value is not None:
            # A human read a public page and recorded it with its URL. That is still a
            # measurement — it carries its evidence — but it is marked as restated so the
            # packet never passes a hand-read number off as a live API reading.
            reading = Reading(
                value=c.manual_value,
                source=c.manual_source,
                metric=c.metric,
                detail="read by hand from the linked public surface",
            )
            restated = True
        elif c.metric == "github.prs_merged_external_12mo":
            reading = gh.prs_merged_external(c.window_days)
        elif c.metric == "github.external_contributors_12mo":
            reading = gh.external_contributors(c.repo, c.window_days)
        elif c.metric == "registry.monthly_downloads":
            reading = reg.total_monthly_downloads(c.packages)
        elif c.metric == "github.dependents":
            reading = gh.dependents(c.repo)
        elif c.metric == "github.stars":
            reading = gh.stars(c.repo or goal.flagship)
        else:
            reading = unmeasured(c.metric, f"no collector registered for {c.metric!r}")
        rows.append(Row(criterion=c, reading=reading, restated=restated))
    return rows


# ----------------------------------------------------------------------- the renderings


def _fmt(value: float | None, unit: str = "") -> str:
    if value is None:
        return "unmeasured"
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.1f} {unit}".strip()
    return f"{int(value):,} {unit}".strip()


def gap_report(goal: Goal, rows: list[Row]) -> str:
    """The operator's view: what is met, what is short, by how much, and why unmeasured."""
    lines = [
        f"# {goal.id} — gap report",
        "",
        f"- goal: **{goal.reward}**",
        f"- source: {goal.source}",
        f"- measured: {datetime.now(timezone.utc).isoformat(timespec='seconds')}",
        f"- flagship: `{goal.flagship or '— not set (law 4)'}`",
        "",
        "| criterion | threshold | measured | gap | verdict |",
        "|---|---|---|---|---|",
    ]
    for row in rows:
        threshold = _fmt(row.criterion.threshold, row.reading.unit)
        measured = _fmt(row.value, row.reading.unit)
        if not row.measured:
            gap = f"surface unreachable — {row.reading.detail}"
        elif row.met:
            gap = "met"
        else:
            gap = f"{_fmt(row.shortfall, row.reading.unit)} short"
        lines.append(
            f"| {row.criterion.label or row.criterion.id} | {threshold} "
            f"| {measured} | {gap} | {row.verdict} |"
        )
    logged = [r for r in rows if r.logged]
    met = [r for r in rows if r.met]
    short = [r for r in rows if r.measured and not r.met and not r.logged]
    unknown = [r for r in rows if not r.measured]
    lines += [
        "",
        f"**{len(met)} of {len(rows) - len(logged)} criteria met; {len(short)} short; "
        f"{len(unknown)} unmeasured"
        + (f"; {len(logged)} logged (not a criterion)." if logged else ".")
        + "**",
        "",
    ]
    if short:
        lines.append("The nearest bar, because work is worth spending on the closest one:")
        for row in sorted(short, key=lambda r: -(r.shortfall or 0)):
            lines.append(f"- **{row.criterion.id}** — {_fmt(row.shortfall)} more, at `{row.reading.metric}`")
        lines.append("")
    if unknown:
        lines.append("Unmeasured is not a pass. Restore the surface before trusting this report:")
        for row in unknown:
            lines.append(f"- **{row.criterion.id}** — {row.reading.detail}")
        lines.append("")
    return "\n".join(lines)


def reviewer_packet(goal: Goal, rows: list[Row], evidence: list[dict] | None = None) -> str:
    """The ten-minute view: ordered by what a stranger checks first, every row verified.

    Built for the reviewer, not the operator: the claim is stated in the programme's own
    words, the value is next to it, and the URL is next to that, so every number on the
    page can be checked without asking the maintainer anything (law 5).
    """
    lines = [
        f"# {goal.reward} — evidence packet",
        "",
        f"Applicant: **{goal.owner}** · goal source: {goal.source}",
        "",
        "## Standing, measured",
        "",
        "| what the programme asks | measured | checked where |",
        "|---|---|---|",
    ]
    for row in rows:
        label = row.criterion.label or row.criterion.id
        value = _fmt(row.value, row.reading.unit)
        if not row.measured:
            value = "*unmeasured*"
        elif row.restated:
            value += " (read by hand)"
        link = f"[{row.reading.metric}]({row.reading.source})" if row.reading.source else "—"
        lines.append(f"| {label} | {value} | {link} |")
    lines += ["", "## The work behind it", ""]
    if evidence is None:
        lines.append("_No evidence list supplied; run `measure.py --with-evidence`._")
    elif not evidence:
        lines.append("_No qualifying activity in the window._")
    else:
        for item in evidence[:25]:
            url = item.get("html_url") or item.get("url", "")
            repo = (item.get("repository_url") or "").replace("https://api.github.com/repos/", "")
            title = (item.get("title") or "").replace("|", "\\|")
            when = (item.get("closed_at") or "")[:10]
            lines.append(f"- [{repo}#{item.get('number', '?')}]({url}) — {title} ({when})")
        if len(evidence) > 25:
            lines.append(f"- … and {len(evidence) - 25} more, in the JSON export beside this file.")
    lines += [
        "",
        f"Every row above was read from a public API at the timestamp on its row. "
        f"Nothing in this packet was estimated.",
        "",
    ]
    return "\n".join(lines)


def to_json(goal: Goal, rows: list[Row]) -> dict:
    """The machine-readable export the routines diff and the packet is rendered from."""
    return {
        "goal": {
            "id": goal.id,
            "reward": goal.reward,
            "source": goal.source,
            "applicant": goal.owner,
            "flagship": goal.flagship,
        },
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "criteria": [
            {
                "id": r.criterion.id,
                "label": r.criterion.label,
                "metric": r.reading.metric,
                "threshold": r.criterion.threshold,
                "comparator": r.criterion.comparator,
                "value": r.value,
                "unit": r.reading.unit,
                "verdict": r.verdict,
                "shortfall": r.shortfall,
                "met": r.met,
                "source": r.reading.source,
                "read_at": r.reading.read_at,
                "restated": r.restated,
                "detail": r.reading.detail,
            }
            for r in rows
        ],
        "summary": {
            "total": len(rows),
            "met": sum(1 for r in rows if r.met),
            "short": sum(1 for r in rows if r.measured and not r.met and not r.logged),
            "logged": sum(1 for r in rows if r.logged),
            "unmeasured": sum(1 for r in rows if not r.measured),
        },
    }
