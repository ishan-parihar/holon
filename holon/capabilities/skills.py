"""The skills library: how employees know how to do their jobs.

A skill is a directory with a SKILL.md (frontmatter + protocol) and optional files it points
to (references/*.md, briefs/<duty>.md). Three layers, first match wins per file:

    $HOLON_HOME/skills/@<dept>/<name>/…   tailored for one department
    $HOLON_HOME/skills/<name>/…           tailored for this organization
    holon/skills/<name>/…                 the standard library shipped with Holon

so a steward can tailor one file of one skill for one department without forking the rest.
Agents read skills through `holon skill show|invoke` (any harness) or from an exported copy
(`holon skill export`, for harnesses with native skill loading). Both resolve the same layers.
"""

from __future__ import annotations

import re
import shutil
from importlib import resources
from pathlib import Path
from string import Template
from typing import Callable

from holon.core.paths import Home
from holon.core.vocab import SKILL_KINDS as KINDS

REQUIRED = ("name", "description", "kind")
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{1,62}$")
LINK_RE = re.compile(r"`((?:references|briefs)/[\w./-]+\.md)`")


class SkillError(LookupError):
    pass


def parse_frontmatter(text: str) -> tuple[dict, str]:
    """`key: value` lines between --- fences; `[a, b]` values become lists."""
    if not text.startswith("---\n"):
        return {}, text
    end = text.find("\n---", 4)
    if end < 0:
        return {}, text
    meta = {}
    for line in text[4:end].splitlines():
        if ":" not in line or line.startswith((" ", "#")):
            continue
        k, v = line.split(":", 1)
        v = v.strip()
        if v.startswith("[") and v.endswith("]"):
            meta[k.strip()] = [x.strip().strip("\"'") for x in v[1:-1].split(",") if x.strip()]
        else:
            meta[k.strip()] = v.strip("\"'")
    return meta, text[end + 4:].lstrip("\n")


class Library:
    def __init__(self, home: Home | None):
        self.home = home
        self.stdlib = Path(str(resources.files("holon").joinpath("skills")))

    @property
    def instance(self) -> Path | None:
        return self.home.root / "skills" if self.home else None

    def layers(self, dept: str | None = None) -> list[tuple[str, Path]]:
        out = []
        if self.instance:
            if dept:
                out.append((f"dept:{dept}", self.instance / f"@{dept}"))
            out.append(("instance", self.instance))
        out.append(("stdlib", self.stdlib))
        # OPEN-2: a plugin may declare a `skill` hook whose target is a directory holding SKILL.md.
        # Its parent becomes a plugin layer, read by THIS loader (the only reader of the skill
        # layout), so a packaged skill resolves by name like any other -- not a dead manifest. A
        # plugin layer sorts AFTER stdlib so a tailored instance skill still wins; an absent target
        # is reported by `plugin check`, never silently dropped (the layer simply is not added).
        if self.home is not None:
            from holon.core import plugin_hooks as plugins
            for h in plugins.hooks(self.home, "skill"):
                if h["error"] or h["path"] is None:
                    continue
                skill_root = h["path"] if h["path"].is_dir() else h["path"].parent
                if (skill_root / "SKILL.md").is_file():
                    out.append((f"plugin:{h['plugin']}", skill_root.parent))
        return out

    def names(self, dept: str | None = None) -> list[str]:
        found = set()
        for _, root in self.layers(dept):
            if root.is_dir():
                found |= {p.parent.name for p in root.glob("*/SKILL.md") if not p.parent.name.startswith("@")}
        return sorted(found)

    def resolve(self, name: str, file: str = "SKILL.md", dept: str | None = None) -> tuple[str, Path]:
        if not NAME_RE.match(name) or (dept is not None and not NAME_RE.match(dept)):
            raise SkillError(f"invalid skill name {name!r}")
        if ".." in Path(file).parts or Path(file).is_absolute():
            raise SkillError(f"invalid skill file {file!r}")
        for layer, root in self.layers(dept):
            p = root / name / file
            if p.is_file():
                return layer, p
        raise SkillError(f"no skill file {name}/{file}" + (f" (dept {dept})" if dept else ""))

    def read(self, name: str, file: str = "SKILL.md", dept: str | None = None) -> str:
        return self.resolve(name, file, dept)[1].read_text()

    def meta(self, name: str, dept: str | None = None) -> dict:
        layer, path = self.resolve(name, "SKILL.md", dept)
        m, _ = parse_frontmatter(path.read_text())
        files = sorted({str(p.relative_to(r / name)) for _, r in self.layers(dept) if (r / name).is_dir()
                        for p in (r / name).rglob("*.md") if p.name != "SKILL.md"})
        return {**m, "source": layer, "path": str(path), "files": files}

    def catalog(self, dept: str | None = None, role: str | None = None) -> list[dict]:
        out = [self.meta(n, dept) for n in self.names(dept)]
        return [m for m in out if not role or role in (m.get("roles") or [])]

    def search(self, query: str, dept: str | None = None, limit: int = 6) -> list[str]:
        """A lexical scan of the resolved skill corpus for `recall` (R-1): the corpus is small,
        so the scan is in-memory with no index and no new store. Returns "skill/file: matched
        heading or line" strings."""
        from holon.capabilities.memory import fts_query
        q = fts_query(query)
        if not q:
            return []
        terms = [t.strip('"') for t in q.split(" OR ")]
        hits: list[tuple[int, str]] = []
        for name in self.names(dept):
            m = self.meta(name, dept)
            for f in ["SKILL.md"] + m["files"]:
                try:
                    layer, path = self.resolve(name, f, dept)
                except SkillError:
                    continue
                for line in path.read_text(errors="replace").splitlines():
                    low = line.lower()
                    score = sum(1 for t in terms if t in low)
                    if score:
                        hits.append((score, f"{name}/{f}: {line.strip()[:160]}"))
        hits.sort(key=lambda h: -h[0])
        seen: set[str] = set()
        out = []
        for _, line in hits:
            key = line.split(":", 1)[0]
            if key in seen:
                continue
            seen.add(key)
            out.append(line)
            if len(out) >= limit:
                break
        return out

    @staticmethod
    def render(text: str, variables: dict) -> str:
        return Template(text).safe_substitute({k: v for k, v in variables.items() if v is not None})

    # ── authoring ─────────────────────────────────────────────────────────
    def departments(self) -> list[str]:
        """The departments that have their own layer (`$HOLON_HOME/skills/@<dept>/`).

        A directory is a layer whether or not it holds a skill yet, because `new` and `fork` create
        it on demand and a department that has not tailored anything is not thereby excluded.
        """
        if not self.instance or not self.instance.is_dir():
            return []
        # `@` with nothing after it is a directory some tool made, not a department: the name is
        # validated as it is, never defaulted into a value that would pass.
        return sorted(p.name[1:] for p in self.instance.glob("@*")
                      if p.is_dir() and NAME_RE.match(p.name[1:]))

    def duplicates(self) -> list[dict]:
        """The DISTILLATION QUEUE: a skill tailored in more than one department.

        `fork` only ever copies DOWN the layers, so a department that improves a skill keeps the
        improvement to itself -- and two departments that both tailored the same skill are carrying
        two copies of one capability, which is the redundancy `cap audit` cannot see because it
        counts SERVICES rather than skills. This is the report that makes the upward path get used;
        it is a candidate list, not a verdict, for the same reason `cap audit`'s collisions are:
        `release-checklist` in eng and in ops may be two genuinely different jobs.
        """
        rows = []
        depts = self.departments()
        for name in sorted({n for d in depts for n in self.names(d)}):
            holders = [d for d in depts if (self.instance / f"@{d}" / name / "SKILL.md").is_file()]
            if len(holders) < 2:
                continue
            meta = self.meta(name, holders[0])
            rows.append({"name": name, "depts": holders, "kind": meta.get("kind"),
                         "description": (meta.get("description") or "")[:140],
                         # the org layer already carrying it is the row's ANSWER, not its absence:
                         # the duplication is real either way, and a queue that empties when the
                         # remedy lands would stop reporting the second department's copy
                         "org": (self.instance / name / "SKILL.md").is_file()})
        return rows

    def promote(self, name: str, dept: str, force: bool = False) -> list[Path]:
        """Copy a department's own skill UP into the organization layer, where everyone resolves it.

        The missing half of `fork`. The three layers have always been a ladder and only the downward
        direction had a writer, so the layer that makes a capability reusable by the whole
        organization was read-only in practice. The capability registry already had this edge for
        scripts (`bylaws draft` -> the Chair promotes a unit); this is the same edge for a skill.

        Three refusals, each a decision somebody would otherwise have made by accident:

        * the department has no such skill -- only a department's OWN tailoring can be distilled,
          so a stdlib skill is refused rather than copied onto itself;
        * the organization layer already carries it -- a shared layer is not overwritten silently,
          `force` is the deliberate act;
        * the name or the department is not a name -- the same rule `resolve` applies.
        """
        if not self.instance:
            raise SkillError("promoting needs an instance (HOLON_HOME)")
        if not NAME_RE.match(name or "") or not NAME_RE.match(dept or ""):
            raise SkillError(f"invalid skill or department name {name!r} / {dept!r}")
        src = self.instance / f"@{dept}" / name
        if not (src / "SKILL.md").is_file():
            raise SkillError(f"no skill {name!r} in the {dept} layer: only a department's own "
                             f"tailoring can be promoted")
        dst = self.instance / name
        if dst.exists() and not force:
            raise SkillError(f"the organization layer already carries {name!r}; pass --force to "
                             f"replace it")
        files = ["SKILL.md"] + [str(p.relative_to(src)) for p in sorted(src.rglob("*.md"))
                                if p.name != "SKILL.md"]
        written = []
        for f in files:
            target = dst / f
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / f, target)
            written.append(target)
        # WHERE IT CAME FROM, in the file every reader already parses. A distilled skill that does
        # not say so is indistinguishable from an org skill, and the department that did the work
        # loses the credit for it.
        text = (dst / "SKILL.md").read_text()
        if not re.search(r"^promoted_from:", text, flags=re.M):
            line = f"promoted_from: {dept}\n"
            text = (f"---\n{line}" + text[4:]) if text.startswith("---\n") \
                else f"---\n{line}---\n\n{text}"
            (dst / "SKILL.md").write_text(text)
        return written

    def fork(self, name: str, dept: str | None = None, file: str | None = None) -> list[Path]:
        """Copy the resolved skill (or one file of it) into the instance or department layer for tailoring.

        The file name is validated the way `resolve` validates it: a name that climbs out of the
        skill (`../..`) is refused. Without that, `skill fork x --file ../../SECRET` copied a file
        from OUTSIDE the library into the instance (measured 2026-11-05 while auditing the
        Command Center's argument surface): `fork` built the paths by hand where `resolve` refuses
        them, so the one reader that checks names did not check files.
        """
        if not self.instance:
            raise SkillError("forking needs an instance (HOLON_HOME)")
        if file is not None and (".." in Path(file).parts or Path(file).is_absolute()):
            raise SkillError(f"invalid skill file {file!r}")
        target = self.instance / (f"@{dept}" if dept else "") / name
        files = [file] if file else ["SKILL.md"] + self.meta(name, dept)["files"]
        written = []
        for f in files:
            dst = target / f
            if dst.exists():
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            # tailor from the next layer down, never from the layer being written
            src_layers = [p for _, p in self.layers(dept) if p != target.parent]
            for root in src_layers:
                if (root / name / f).is_file():
                    shutil.copy2(root / name / f, dst)
                    written.append(dst)
                    break
        return written

    def new(self, name: str, kind: str, description: str, roles: list[str] | None = None,
            dept: str | None = None) -> Path:
        if not NAME_RE.match(name):
            raise SkillError("skill names are lowercase words joined by hyphens")
        if kind not in KINDS:
            raise SkillError(f"kind must be one of {KINDS}")
        if not self.instance:
            raise SkillError("creating a skill needs an instance (HOLON_HOME)")
        if name in self.names(dept):
            raise SkillError(f"skill {name} exists; use `holon skill fork {name}` to tailor it")
        d = self.instance / (f"@{dept}" if dept else "") / name
        (d / "references").mkdir(parents=True)
        (d / "SKILL.md").write_text(
            f"---\nname: {name}\ndescription: {description}\nkind: {kind}\nroles: [{', '.join(roles or [])}]\n"
            f"version: 1\n---\n\n# {name}\n\n## When to use\n\n## Protocol\n\n1. \n\n## Output\n\n"
            "## References\n\n- `references/` (add files and link them here)\n")
        return d / "SKILL.md"

    def check(self, dept: str | None = None, roles: list[str] | None = None) -> list[str]:
        problems = []
        for name in self.names(dept):
            m = self.meta(name, dept)
            where = f"{name} ({m['source']})"
            for k in REQUIRED:
                if not m.get(k):
                    problems.append(f"{where}: frontmatter is missing '{k}'")
            if m.get("name") and m["name"] != name:
                problems.append(f"{where}: frontmatter name {m['name']!r} does not match its directory")
            if m.get("kind") and m["kind"] not in KINDS:
                problems.append(f"{where}: kind must be one of {KINDS}")
            if m.get("kind") == "playbook":
                try:
                    if not [x for x in self.read(name, "rubric.md", dept).splitlines() if x.startswith("- ")]:
                        problems.append(f"{where}: rubric.md lists no criterion ('- ' lines)")
                except SkillError:
                    problems.append(f"{where}: a playbook needs rubric.md")
            if roles is not None:
                bad = set(m.get("roles") or []) - set(roles)
                if bad:
                    problems.append(f"{where}: unknown role(s) {sorted(bad)}")
            for f in ["SKILL.md"] + m["files"]:
                for link in LINK_RE.findall(self.read(name, f, dept)):
                    try:
                        self.resolve(name, link, dept)
                    except SkillError:
                        problems.append(f"{where}: {f} links to missing {link}")
        return problems

    def export(self, dest: Path, variables: dict, names: list[str] | None = None, dept: str | None = None,
              writer: "Callable[[Path, str], None] | None" = None) -> list[Path]:
        """Materialize resolved, rendered skills for a harness that loads skills from disk.

        `writer(path, body)` writes one rendered file. The default is a plain `write_text`, which
        is right for a destination the kernel user owns (a run dir, a scratch instance's export).
        A harness's adapter home is the exception: the trust boundary grants it as a WRITE root
        for the agent user, so `isolation apply` gives the agent `rwX` over the WHOLE tree --
        including the skills subdir the kernel re-exports into. Measured live 2026-11-01: the
        live harness's adapter home held 57 agent-owned skill files, the re-export refused with
        `Errno 13 Permission denied`, and the harness was served skills that were stale from
        then on: one defunct skill looks exactly like no change at all. When the export's own
        files are the agent's, the kernel cannot write them (a chown makes the tree the agent's,
        and POSIX then denies the kernel on the directory too), so the write routes THROUGH the
        boundary's runner as the agent user. `Kernel.export_skills` supplies that writer.
        """
        if writer is None:
            def writer(p: Path, body: str) -> None:  # plain write, for a kernel-owned destination
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(body)
            def ensure_parent(p: Path) -> None:
                p.parent.mkdir(parents=True, exist_ok=True)
        else:
            def ensure_parent(p: Path) -> None:
                try:
                    p.parent.mkdir(parents=True, exist_ok=True)
                except PermissionError:
                    pass  # the directory already exists and is not ours: the writer's job
        out = []
        for name in names or self.names(dept):
            m = self.meta(name, dept)
            for f in ["SKILL.md"] + m["files"]:
                p = dest / name / f
                ensure_parent(p)
                body = self.render(self.read(name, f, dept), variables)
                # replace, never open-in-place: a file the agent owns cannot be written by the
                # kernel user, so an open that fails would lose the export silently (a stale
                # skill). Unlink-and-create hands ownership to whoever the next writer is.
                try:
                    p.unlink()
                except (FileNotFoundError, PermissionError):
                    pass
                writer(p, body)
            out.append(dest / name)
        return out
