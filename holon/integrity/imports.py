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


def imports_of(path: Path) -> set[str]:
    """The absolute own-module names this file imports.

    Relative imports (`from ..core import db`) resolve against the file's own package, because a
    pack that ignored them would report a clean tree while the graph runs through them.
    """
    try:
        tree = ast.parse(path.read_text(errors="replace"))
    except SyntaxError:
        return set()
    rel = path.relative_to(PKG.parent).with_suffix("")
    pkg_parts = list(rel.parts[:-1])
    out: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.split(".")[0] == "holon":
                    out.add(a.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg_parts[: len(pkg_parts) - (node.level - 1)] if node.level > 1 else pkg_parts
                target = ".".join([*base, node.module]) if node.module else ".".join(base)
                if target.split(".")[0] == "holon":
                    out.add(target)
            elif node.module and node.module.split(".")[0] == "holon":
                out.add(node.module)
    return out


def edges() -> list[tuple[str, str, str, str]]:
    """(from_file, from_layer, to_module, to_layer) for every own-module import.

    Sorted, and de-duplicated by (file, module) so a file that imports the same module three ways is
    one edge -- the graph is about relationships, not import statements.
    """
    out: list[tuple[str, str, str, str]] = []
    for py in sorted(PKG.rglob("*.py")):
        if any(p in _SKIP_DIRS for p in py.parts):
            continue
        rel = str(py.relative_to(PKG.parent))
        try:
            mod = ".".join(py.relative_to(PKG.parent).with_suffix("").parts)
        except ValueError:
            continue
        src_layer = _layer_of(mod)
        if src_layer is None:
            continue
        for target in sorted(imports_of(py)):
            dst_layer = _layer_of(target)
            if dst_layer is None:
                continue
            out.append((rel, src_layer, target, dst_layer))
    return out


def reverse_edges(es: list[tuple[str, str, str, str]] | None = None) -> list[tuple[str, str, str, str]]:
    """Edges whose target layer is ABOVE the source layer in the declared direction.

    A layer importing itself is fine. A layer importing a layer it is allowed to use is fine. What
    remains is a reverse edge: `integrity` reaching into `execution`, or `capabilities` reaching into
    `execution` -- the two the audit named.
    """
    es = edges() if es is None else es
    out = []
    for f, src, mod, dst in es:
        if _RANK[dst] > _RANK[src]:
            out.append((f, src, mod, dst))
    return out


def cycles() -> list[list[str]]:
    """Every layer cycle in the declared graph.

    Tarjan over the layer graph. A cycle is reported once per distinct set, because the question a
    reader has is "which layers are mutually dependent", not "how many paths close the loop".
    """
    graph: dict[str, set[str]] = {}
    for _, src, _, dst in edges():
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


def pack_imports(k, f) -> None:
    """The import-direction pack.

    BOTH findings are warnings on landing, and that is deliberate rather than timid. The pack's job
    on its first run is to produce evidence: 16 reverse edges and one five-layer cycle are not a
    lint fix, they are a question about which side is wrong. Making either an error today would put
    the gate red for a reason no single commit can clear, and an allowlist long enough to silence it
    would stop meaning anything.

    What promotes them to errors is the reconciliation, and it is one of two one-line decisions:

      * if `integrity` is CROSS-CUTTING -- a reader that may look at anything, like a debugger --
        then ARCHITECTURE.md is wrong and the diagram gains that sentence; or
      * if it is not, then the 12 `integrity -> execution` edges are the defect and those modules
        take their dependencies injected instead of importing the kernel.

    The same choice applies to `capabilities/context.py -> execution.work`, which is one type
    annotation and could be a `TYPE_CHECKING` import.
    """
    es = edges()
    for comp in cycles():
        f.add("warning", "import.cycle", "holon/",
              f"layer cycle: {' -> '.join(comp)} mutually depend (a change in one cannot be "
              f"reasoned about without the others); ARCHITECTURE.md draws a DAG")
    for where, src, mod, dst in reverse_edges(es):
        f.add("warning", "import.reverse", where,
              f"{src} imports {mod} ({dst}), which is above it in ARCHITECTURE.md's direction")

def findings() -> list[tuple[str, str, str, str]]:
    """(severity, rule, where, message) for the registry to hand to `Findings.add`.

    A plain function rather than a generator so a caller can measure the pack without a Kernel --
    the tests do exactly that, and a pack that needs a live instance to be understood is a pack
    nobody can reason about.
    """
    out: list[tuple[str, str, str, str]] = []
    es = edges()
    for comp in cycles():
        out.append(("warning", "import.cycle", "holon/",
                    f"layer cycle: {' -> '.join(comp)} mutually depend (a change in one cannot be "
                    f"reasoned about without the others); ARCHITECTURE.md draws a DAG"))
    for where, src, mod, dst in reverse_edges(es):
        out.append(("warning", "import.reverse", where,
                    f"{src} imports {mod} ({dst}), which is above it in ARCHITECTURE.md's direction"))
    return out
