#!/usr/bin/env python3
"""The execution-layer census the agentic-experience review asked for (its §3 instrument list).

Question: is holon/execution/ one module split 21 ways, or 21 that should be ~4, or sparse
acyclic leaves that are valid seams? Directory counts cannot tell; this measures:

  1. per-module fan-in / fan-out (module-scope holon.execution imports),
  2. strongly connected components (Tarjan, stdlib),
  3. co-change frequency: how often two modules changed in the SAME commit (git log).

Population: holon/execution/*.py minus __init__, at HEAD. Excluded: holon/vendor/, __pycache__.
Run from the repo root: python3 research/audits/context-pack-2026-11-19-agentic-experience/census_execution.py
"""
import ast
import collections
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3]
PKG = ROOT / "holon" / "execution"


def modules():
    return sorted(p.stem for p in PKG.glob("*.py") if p.stem != "__init__")


def edges():
    """(src, dst) module-scope imports among the execution modules."""
    out = set()
    for name in modules():
        tree = ast.parse((PKG / f"{name}.py").read_text(errors="replace"))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
                mods = [node.module]
            elif isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            for m in mods:
                if m.startswith("holon.execution."):
                    t = m.split(".")[2]
                    if t in modules() and t != name:
                        out.add((name, t))
    return out


def tarjan(nodes, edges):
    """Strongly connected components (iterative, stdlib only)."""
    index, low, on, stack, idx, sccs = {}, {}, {}, [], [0], []
    sys.setrecursionlimit(10000)
    adj = collections.defaultdict(list)
    for a, b in edges:
        adj[a].append(b)
    for v in nodes:
        if v in index:
            continue
        work = [(v, iter(adj[v]))]
        index[v] = low[v] = idx[0]; idx[0] += 1
        stack.append(v); on[v] = True
        while work:
            node, it = work[-1]
            advanced = False
            for w in it:
                if w not in index:
                    index[w] = low[w] = idx[0]; idx[0] += 1
                    stack.append(w); on[w] = True
                    work.append((w, iter(adj[w])))
                    advanced = True
                    break
                elif on.get(w):
                    low[node] = min(low[node], index[w])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                comp = []
                while True:
                    w = stack.pop(); on[w] = False
                    comp.append(w)
                    if w == node:
                        break
                sccs.append(comp)
    return sccs


def cochange():
    """{pair: count} of modules changed in the same commit, from the last 200 commits touching
    holon/execution/."""
    log = subprocess.run(["git", "log", "-200", "--format=%H", "--", "holon/execution"],
                         cwd=ROOT, capture_output=True, text=True).stdout.split()
    counts = collections.Counter()
    for sha in log:
        files = subprocess.run(["git", "show", "--name-only", "--format=", sha],
                               cwd=ROOT, capture_output=True, text=True).stdout.split()
        mods = {pathlib.Path(f).stem for f in files
                if f.startswith("holon/execution/") and f.endswith(".py")
                and pathlib.Path(f).stem != "__init__"}
        for a in mods:
            for b in mods:
                if a < b:
                    counts[(a, b)] += 1
    return counts


def main():
    mods = modules()
    es = edges()
    fin = collections.Counter()
    fout = collections.Counter()
    for a, b in es:
        fout[a] += 1
        fin[b] += 1
    comps = [sorted(c) for c in tarjan(mods, es) if len(c) > 1]
    co = cochange()
    top = [(f"{a}~{b}", n) for (a, b), n in co.most_common(12)]
    print(json.dumps({
        "modules": len(mods),
        "module_scope_edges": len(es),
        "fan_out_top": fout.most_common(8),
        "fan_in_top": fin.most_common(8),
        "nontrivial_sccs": comps,
        "cochange_top": top,
    }, indent=2))


if __name__ == "__main__":
    main()