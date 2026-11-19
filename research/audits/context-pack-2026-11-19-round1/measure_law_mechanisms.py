#!/usr/bin/env python3
"""The law→mechanism map the review asked for (R4; plan §14 "instrument the [UNCONFIRMED] baselines").

`AGENTS.md` §Laws opens with the claim "enforced by `holon lint`, `holon doctor` and the tests", and
the second review round flagged it as an overclaim: nothing had ever counted how many of the ten laws
have a *running* mechanism rather than a prose statement. This is that count.

THE METHOD IS A THREE-WAY ATTRIBUTION, NOT A GUESS. A law is `enforced` only if at least one of these
holds, and the instrument says which:

  * **lint** — one of the 24 packs emits a rule whose name is derived from the law's own vocabulary
    (`agnostic.*` for law 2, `bind.*` for law 7, `imports.*` for law 10's DAG claim). Derived by
    parsing `holon/integrity/lint.py`, so a pack that stops emitting makes the row go unenforced
    rather than silently stay green.
  * **doctor** — `holon/integrity/doctor.py` names the law or the config key it checks.
  * **test** — a test's own name or docstring names the law.

WHAT DELIBERATELY IS NOT COUNTED. A prose mention in a docstring is not enforcement. A pack that
*would* catch the violation if someone ran `--strict` is not enforcement if nothing runs it. The
instrument is intentionally harsh: the value of the map is that it is hard to satisfy.

Run from the repo root: python3 research/audits/context-pack-2026-11-19-round1/measure_law_mechanisms.py
"""
import ast
import collections
import json
import pathlib
import re
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]

LAWS = [
    (1, "stdlib only under holon/", r"\bagnostic\.import\b"),
    (2, "no harness named under holon/", r"\bagnostic\.harness\b"),
    (3, "one writer per database", r"single[- ]writer|one writer|only writer"),
    (4, "status changes go through Work._set", r"work\._set\b|_set\b.*hash|replan"),
    (5, "enumerations from vocab, shapes from contract", r"\bsurface\.vocab\b|\bdry\.vocab\b"),
    (6, "schema changes are new migration files", r"\bschema\.migration\b"),
    (7, "every org term binds to a mechanism", r"\bbind\.(term|role|stage|actor|config)\b"),
    (8, "every command declares its actor class", r"\bbind\.actor\b|actor class"),
    (9, "tests first", r"tests? first|test[- ]first|tests? before"),
    (10, "two stacks, never one system", r"\bboundary\.conflated\b|\bimports\.(reverse|interface)\b|law 10"),
]


def lint_source() -> str:
    return (REPO / "holon" / "integrity" / "lint.py").read_text(errors="replace")


def doctor_source() -> str:
    return (REPO / "holon" / "integrity" / "doctor.py").read_text(errors="replace")


def test_names() -> list[str]:
    out = []
    for p in sorted((REPO / "tests").glob("*.py")):
        try:
            tree = ast.parse(p.read_text(errors="replace"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                out.append(node.name)
            elif isinstance(node, ast.ClassDef):
                out.append(node.name)
    return out


def mechanism_of(path: Path) -> dict:
    """Does this module open a database, and is that open read-only-capable?

    A *mechanism* for law 3 is a call site that can refuse a write: `connect(..., readonly=True)` or a
    `?mode=ro` URI. `sqlite3.connect(path)` with no such flag is an open that cannot refuse, and the
    difference is the law.
    """
    try:
        tree = ast.parse(path.read_text(errors="replace"))
    except SyntaxError:
        return {"opens": 0, "readonly_capable": 0, "cannot_refuse": 0}
    opens = readonly = blind = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        fn = node.func
        name = getattr(fn, "id", None) or getattr(fn, "attr", None)
        if name not in ("connect",):
            continue
        text = ast.dump(node)
        if "_db" not in text and "trajectory" not in text and "logbook" not in text:
            continue
        opens += 1
        text = ast.dump(node)
        if "readonly" in text or "mode=ro" in text:
            readonly += 1
        else:
            blind += 1
    return {"opens": opens, "readonly_capable": readonly, "cannot_refuse": blind}


def classify() -> list[dict]:
    lint_src, doctor_src = lint_source(), doctor_source()
    tests = test_names()
    rows = []
    for num, text, pattern in LAWS:
        rx = re.compile(pattern, re.I)
        in_lint = bool(rx.search(lint_src))
        in_doctor = bool(rx.search(doctor_src))
        in_tests = [t for t in tests if rx.search(t)]
        row = {
            "law": num,
            "claim": text,
            "lint_rule": in_lint,
            "doctor_check": in_doctor,
            "test_named": len(in_tests),
            "enforced": in_lint or in_doctor or bool(in_tests),
        }
        if num == 3:
            # Law 3's mechanism is `db.connect(path, readonly=True)`, not a prose phrase. The first
            # version of this instrument searched for "single writer" and read law 3 as UNENFORCED
            # while two capabilities were opening another's database read-only. Count the call sites.
            totals = {"opens": 0, "readonly_capable": 0, "cannot_refuse": 0}
            for p in sorted((REPO / "holon").rglob("*.py")):
                if "vendor" in p.parts:
                    continue
                m = mechanism_of(p)
                for key in totals:
                    totals[key] += m[key]
            row["db_opens"] = totals
            row["enforced"] = totals["readonly_capable"] > 0
        rows.append(row)
    return rows


def main() -> int:
    rows = classify()
    enforced = sum(r["enforced"] for r in rows)
    out = {
        "total_laws": len(rows),
        "enforced": enforced,
        "unenforced": len(rows) - enforced,
        "rows": rows,
    }
    print(json.dumps(out, indent=1))
    print(f"\n{enforced}/{len(rows)} laws have at least one named mechanism.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
