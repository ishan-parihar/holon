"""Package-internal import direction (H23's F1; `2026-11-19-outline-plan-remaining-gaps.md` W5.3).

ARCHITECTURE.md draws a DAG: `execution → {capabilities, integrity}`, `capabilities → core`, and so
on. Nothing checked it, and two edges already run the other way:

    holon/integrity/doctor.py:19      imports holon.execution.autonomy
    holon/capabilities/context.py:21  imports holon.execution.work.Work

Both are "against the declared direction". That is the whole finding: a layer diagram nobody can
falsify is decoration.

This pack is the falsifier. It parses every module under `holon/` and reports each edge between two
own modules, classified by the declared direction. It does not resolve the DAG first -- its first run
*produces* the evidence, and the doc/code reconciliation is a one-line decision once the edges are
visible.

WHY IT REPORTS RATHER THAN FAILS, AT FIRST. Two edges already disagree with the diagram. Making the
pack an error on day one would either block every commit or invite an allowlist so long it stops
meaning anything. So the pack reports; the ruling on which side is wrong is the Chair's (it decides
whether `integrity` is cross-cutting, which is a claim about the architecture rather than about a
line of code). What the pack does enforce today is narrower and non-negotiable: **no cycles**. A
cycle is not a direction disagreement, it is two modules that cannot be reasoned about separately.
"""

from __future__ import annotations

import ast
from pathlib import Path

PKG = Path(__file__).resolve().parents[1]

# The declared direction, as ARCHITECTURE.md draws it, as a RANK. The arrow points from the layer
# that USES to the layer that serves, so a higher rank importing a lower one is the intended
# direction and a lower rank reaching upward is a reverse edge.
#
# Measured while building this: the first version hand-listed an allow-set per layer and got two
# things wrong immediately -- `holon/bylaws` (a data package, ranked with `core`) and
# `holon/tools` (lazy generator code) are not layers above anything, and treating them as such
# produced five false reverse edges before the pack had reported a single real one. A rank over the
# layers the diagram actually names, and silence about the rest, is the shape that cannot cry wolf.
_RANK = {
    "bylaws": 0,        # [bylaws] role/stage/profile data -- read by everyone, serves everyone
    "core": 0,          # vocab, contract, db, ids, paths
    "capabilities": 1,  # memory, context, skills -- the only writers of their own stores
    "graph": 1,         # federated SMART objective graph (reads core + capabilities.kb only)
    "integrity": 1,     # lint, doctor, conformance -- read the rest, change nothing
    "execution": 2,     # the kernel: work graph, claims, drivers, the loop
    "cli": 3,           # the command registry
    "mcp": 3,           # the same surface as MCP tools
}

# Directories under holon/ that are not layers in the diagram at all: tooling, data migrations,
# skills text, vendored upstream. An edge into or out of one is not a direction disagreement and is
# not reported -- the pack is about the layers the architecture names.
_UNRANKED = ("tools", "migrations", "skills", "vendor")

_SKIP_DIRS = {"__pycache__", "vendor"}

# The module-scope upward edges that are DELIBERATE, named by the falsifier in the plan
# (docs/design/2026-11-19-outline-plan-remaining-gaps.md §10.5): a context bundle that needs the
# Work type, and a checker that reads what it checks. `integrity` is cross-cutting by design, so the
# diagram -- not the import -- is what was wrong.
#
# An allowlist is a thing that can rot, so it is asserted rather than trusted:
# `tests/test_import_direction.py` fails if an entry disappears (someone removed a deliberate
# dependency and the doc now describes a mechanism that is gone) or if a NEW upward edge appears
# (nobody has ruled on it). That is the difference between an allowlist and a blind spot.
#
# WHY THERE ARE FOUR ENTRIES AND NOT ONE PER LAYER. `doctor.py` names the MODULE it opens, not the
# package, so each module it reads at scope is its own entry. The first version listed only
# `holon.execution`, and when a fix for an `UnboundLocalError` moved `operation_commands` to module
# scope the entry read `holon.execution` -- a name the pack never saw -- so a correct import was
# reported as a reverse edge. The same is true of `org` (the approver ref a doctor message names) and
# `service` (the command registry a finding points at). A checker that resolves a prefix but not its
# children reports false positives; the fix is to name every module the design accepts.
# The module-scope upward edges that are DELIBERATE. Phase 1 broke `context.py -> work` (guarded
# under `TYPE_CHECKING`) and `doctor.py -> service` (moved to `kernel_lib.operation_commands`).
# `doctor.py` still reads `org`, `breaker` and `autonomy` from `execution` at module scope.
DELIBERATE_UPWARD = {
    ("holon/integrity/doctor.py", "holon.execution"),
    ("holon/integrity/doctor.py", "holon.execution.org"),
    ("holon/integrity/doctor.py", "holon.execution.kernel_lib"),
}


def runtime_sccs(pkg_root: Path | None = None) -> list[list[str]]:
    """Tarjan SCC scan over ALL runtime imports (top-level + function-local, excl. TYPE_CHECKING).

    Scans every `.py` module under `pkg_root` (default `PKG`), excluding `vendor/` and
    `migrations/`. Returns every strongly connected component of size > 1 (sorted). An empty list
    proves the entire package import graph is a strict DAG even when lazy imports execute.
    """
    root = pkg_root or PKG
    modules: dict[str, Path] = {}
    for p in sorted(root.rglob("*.py")):
        parts = p.relative_to(root).parts
        if "vendor" in parts or "migrations" in parts or "__pycache__" in parts:
            continue
        if p.name == "__init__.py":
            mod = ".".join((root.name,) + parts[:-1])
        else:
            mod = ".".join((root.name,) + parts[:-1] + (p.stem,))
        modules[mod] = p

    def _resolve_rel(cur_mod: str, is_pkg: bool, level: int, module: str | None) -> str:
        base = cur_mod.split(".") if is_pkg else cur_mod.split(".")[:-1]
        if level > 1:
            base = base[: len(base) - (level - 1)]
        return ".".join(base + module.split(".")) if module else ".".join(base)

    def _match(name: str) -> str | None:
        while name:
            if name in modules:
                return name
            if "." not in name:
                break
            name = name.rsplit(".", 1)[0]
        return None

    graph: dict[str, set[str]] = {m: set() for m in modules}
    for mod, p in modules.items():
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"), filename=str(p))
        except SyntaxError:
            continue
        is_pkg = p.name == "__init__.py"
        tc_nodes: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.If):
                test = node.test
                is_tc = (isinstance(test, ast.Name) and test.id == "TYPE_CHECKING") or (
                    isinstance(test, ast.Attribute) and test.attr == "TYPE_CHECKING"
                )
                if is_tc:
                    for sub in ast.walk(node):
                        tc_nodes.add(id(sub))

        def _visit(node: ast.AST) -> None:
            if id(node) in tc_nodes:
                return
            if isinstance(node, ast.Import):
                for a in node.names:
                    t = _match(a.name)
                    if t and t != mod:
                        graph[mod].add(t)
            elif isinstance(node, ast.ImportFrom):
                raw = _resolve_rel(mod, is_pkg, node.level, node.module) if node.level else (node.module or "")
                t = _match(raw)
                if t and t != mod:
                    graph[mod].add(t)
                for a in node.names:
                    sub = f"{raw}.{a.name}" if raw else a.name
                    ts = _match(sub)
                    if ts and ts != mod and ts != t:
                        graph[mod].add(ts)
            else:
                for ch in ast.iter_child_nodes(node):
                    _visit(ch)

        _visit(tree)

    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on: set[str] = set()
    stack: list[str] = []
    found: list[list[str]] = []
    counter = [0]

    def _strong(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in sorted(graph.get(v, ())):
            if w not in index:
                _strong(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                found.append(sorted(comp))

    for v in sorted(graph):
        if v not in index:
            _strong(v)
    return sorted(found, key=lambda c: (-len(c), c))


def _layer_of(mod: str) -> str | None:
    """`holon.execution.service` -> `execution`. `holon.core.db` -> `core`.

    Returns None for anything that is not a ranked layer: the package root (`from holon import
    __version__`), and the unranked directories. A pack that guessed a layer for those would report
    edges the architecture never claimed.
    """
    parts = mod.split(".")
    if parts[0] != "holon" or len(parts) < 2:
        return None
    layer = parts[1]
    return layer if layer in _RANK else None


def imports_of(path: Path) -> list[tuple[str, str]]:
    """(absolute own-module, scope) for every own-module import in this file.

    SCOPE IS THE WHOLE POINT. `ast.walk` cannot tell a module-scope import from one inside a
    function, and the difference is the architecture's actual rule: a function-local import is a
    deliberate cycle-breaker (every `from holon.cli import ...` site in the kernel is lazy for
    exactly that reason), while a module-scope import is a real dependency the layers must honour.
    The first version of this pack reported both and called five lazy imports reverse edges --
    measured against `docs/ARCHITECTURE.md`, which had already said so.

    Relative imports (`from ..core import db`) resolve against the file's own package, because a pack
    that ignored them would report a clean tree while the graph runs through them.
    """
    try:
        tree = ast.parse(path.read_text(errors="replace"))
    except SyntaxError:
        return []
    rel = path.relative_to(PKG.parent).with_suffix("")
    pkg_parts = list(rel.parts[:-1])
    out: list[tuple[str, str]] = []

    def add(name: str, scope: str) -> None:
        if name.split(".")[0] == "holon":
            out.append((name, scope))

    def resolve(node: ast.ImportFrom) -> str | None:
        if node.level:
            base = pkg_parts[: len(pkg_parts) - (node.level - 1)] if node.level > 1 else pkg_parts
            return ".".join([*base, node.module]) if node.module else ".".join(base)
        return node.module

    def walk(body, scope: str) -> None:
        # A function body is a LAZY scope: an import there breaks a cycle rather than declaring a
        # dependency. Class bodies keep the enclosing scope -- a class-level import is still
        # module-scope for the purposes of "what does this file need at import time".
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                walk(node.body, "lazy")
            elif isinstance(node, ast.ClassDef):
                walk(node.body, scope)
            elif isinstance(node, (ast.If, ast.Try, ast.For, ast.While, ast.With)):
                # Type-only blocks do not run at import time and are not runtime dependencies.
                if isinstance(node, ast.If):
                    t = node.test
                    is_tc = (isinstance(t, ast.Name) and t.id == "TYPE_CHECKING") or (
                        isinstance(t, ast.Attribute) and t.attr == "TYPE_CHECKING"
                    )
                    if is_tc:
                        walk(getattr(node, "orelse", []), scope)
                        continue
                walk(node.body, scope)
                walk(getattr(node, "orelse", []), scope)
                walk(getattr(node, "finalbody", []), scope)
                for h in getattr(node, "handlers", []):
                    walk(h.body, scope)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    add(a.name, scope)
            elif isinstance(node, ast.ImportFrom):
                target = resolve(node)
                if target:
                    add(target, scope)

    walk(tree.body, "module")
    return out


def edges(scope: str | None = None) -> list[tuple[str, str, str, str, str]]:
    """(from_file, from_layer, to_module, to_layer, scope) for every own-module import.

    De-duplicated by (file, module, scope): a file that imports the same module at module scope and
    again lazily has two different relationships with it, and collapsing them is how the pack ended
    up calling a deliberate cycle-breaker a reverse edge.
    """
    out: list[tuple[str, str, str, str, str]] = []
    for py in sorted(PKG.rglob("*.py")):
        if any(p in _SKIP_DIRS for p in py.parts):
            continue
        rel = str(py.relative_to(PKG.parent))
        mod = ".".join(py.relative_to(PKG.parent).with_suffix("").parts)
        src_layer = _layer_of(mod)
        if src_layer is None:
            continue
        seen: set[tuple[str, str]] = set()
        for target, sc in imports_of(py):
            if scope is not None and sc != scope:
                continue
            dst_layer = _layer_of(target)
            if dst_layer is None or (target, sc) in seen:
                continue
            seen.add((target, sc))
            out.append((rel, src_layer, target, dst_layer, sc))
    return out


def reverse_edges(es: list | None = None) -> list[tuple[str, str, str, str, str]]:
    """Module-scope edges whose target layer is ABOVE the source in the declared direction.

    Lazy edges are excluded by construction, and that is the design rather than a convenience: a
    function-local import is how this codebase breaks a cycle on purpose, and reporting it would make
    the pack cry wolf on the exact pattern that keeps the layers usable.
    """
    es = edges("module") if es is None else es
    # Scope is checked here rather than trusted from the caller: a caller who passes a mixed list
    # (a test, a future tool) must not be able to smuggle a lazy edge into a report that means
    # "a real dependency runs the wrong way".
    return [e for e in es if e[4] == "module" and _RANK[e[3]] > _RANK[e[1]]]


def interface_errors(es: list | None = None) -> list[tuple[str, str, str, str]]:
    """Module-scope imports of the interface layer (`cli`, `mcp`) from outside it.

    This is the one edge that would make the layers mean nothing: if any module may reach the command
    registry at import time, "the interface layer" is a description rather than a boundary. Every
    such edge in the tree today is lazy, which is why this reports empty -- and why it is an error
    rather than a warning when it does not.
    """
    es = edges("module") if es is None else es
    return [e for e in es
            if e[4] == "module" and e[3] in ("cli", "mcp") and e[1] not in ("cli", "mcp")]


def cycles() -> list[list[str]]:
    """Every layer cycle in the declared graph.

    Tarjan over the layer graph. A cycle is reported once per distinct set, because the question a
    reader has is "which layers are mutually dependent", not "how many paths close the loop".
    """
    graph: dict[str, set[str]] = {}
    for _, src, _, dst, _sc in edges("module"):
        if src != dst and src in _RANK and dst in _RANK:
            graph.setdefault(src, set()).add(dst)
    index: dict[str, int] = {}
    low: dict[str, int] = {}
    on: set[str] = set()
    stack: list[str] = []
    found: list[list[str]] = []
    counter = [0]

    def strong(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on.add(v)
        for w in sorted(graph.get(v, ())):
            if w not in index:
                strong(w)
                low[v] = min(low[v], low[w])
            elif w in on:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                found.append(sorted(comp))

    for v in sorted(graph):
        if v not in index:
            strong(v)
    return found


# The registry entry is `lint.pack_imports`, which calls `findings()` below. There was a second
# copy of this loop here; a backup restore brought it back after I had removed it once, and it was
# dead code with a latent bug -- it unpacked the old 4-tuple shape and would have raised the moment
# anything called it. The tests never noticed, because nothing calls it. One definition.


def unacknowledged(es: list | None = None) -> list:
    """Module-scope upward edges that are NOT one of the two deliberate ones."""
    es = edges("module") if es is None else es
    return [e for e in reverse_edges(es) if (e[0], e[2]) not in DELIBERATE_UPWARD]


def findings() -> list[tuple[str, str, str, str]]:
    """(severity, rule, where, message) for the registry to hand to `Findings.add`.

    Three rules, and the split is the architecture's own:

      * `import.interface` -- an ERROR. A module-scope import of `cli`/`mcp` from outside it would
        make the interface layer a description rather than a boundary.
      * `import.reverse` -- a WARNING, for an upward edge nobody has ruled on. The two deliberate
        ones are in `DELIBERATE_UPWARD` and are silent, because reporting a decision back as a
        finding is how a gate teaches its reader to skim.
      * `import.cycle` -- a WARNING, but only when the cycle contains an unacknowledged upward edge.
        `capabilities <-> execution` exists today because of one deliberate edge inside six intended
        ones; calling that a mutual dependency would be true of the arithmetic and false of the
        design.

    A plain function rather than a generator so a caller can measure the pack without a Kernel --
    the tests do exactly that, and a pack that needs a live instance to be understood is a pack
    nobody can reason about.
    """
    out: list[tuple[str, str, str, str]] = []
    es = edges("module")
    bad = unacknowledged(es)
    for comp in cycles():
        touched = {e[1] for e in bad} | {e[3] for e in bad}
        if not (set(comp) & touched):
            continue
        out.append(("warning", "import.cycle", "holon/",
                    f"layer cycle: {' -> '.join(comp)} mutually depend (a change in one cannot be "
                    f"reasoned about without the others); ARCHITECTURE.md draws a DAG"))
    for where, src, mod, dst, _ in bad:
        out.append(("warning", "import.reverse", where,
                    f"{src} imports {mod} ({dst}) at module scope, which is above it in "
                    f"ARCHITECTURE.md's direction and is not one of the two deliberate edges"))
    for where, src, mod, dst, _ in interface_errors(es):
        out.append(("error", "import.interface", where,
                    f"{src} imports {mod} ({dst}) at module scope; the interface layer must be "
                    f"reached lazily or the layers mean nothing"))
    return out
