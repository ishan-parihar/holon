--- lines 1458-1500 ---
def binding_resolves(binding: str, declared) -> bool:
    """Does a decision record's `binding` name something that enforces it?

    One rule, two readers: `pack_ad` reports `ad.binding` at lint time and `doctor`'s `ad.unbound`
    reports the same fact on the live instance. They disagreed before -- lint knew only
    `[checks.class]` entries, so an AD naming a TEST as its guard was a warning there and an error
    at the doctor, and an AD naming nothing was silent in both. MEASURED 2026-11-24: AD-007 names
    `tests/test_topics.py` (eleven cases asserting exactly its rule) and AD-008 names
    `agent-uid`, which is a check in neither place.

    A binding resolves when it is a `[checks.class]` entry the instance declares, or a test file
    present in this distribution (by path, by `test:` prefix, or dotted).
    """
    b = (binding or "").strip().strip('"').strip("'")
    if not b:
        return False
    # A record may name its binding as the bare class (`gate-closed`, what AD-001..005 use) or as
    # the TOML table path (`[checks.class.gate-closed]`, what the integrity fixtures and several
    # records use). They name the same thing, and comparing only the bare form made a bound record
    # read as unbound -- MEASURED: `test_a_bound_record_is_not_reported` failed on exactly that.
    b = _class_name(b)
    if b in (declared or {}):
        return True
    rel = b[5:] if b.startswith("test:") else b
    for cand in (rel, rel if rel.endswith(".py") else rel + ".py"):
        if (DIST / cand).is_file():
            return True
    if "." in rel and not rel.endswith(".py"):
        return (DIST / (rel.replace(".", "/") + ".py")).is_file()
    return False


def pack_ad(k, f: Findings) -> None:
    """Every AD answers its own contract: a binding or an explicit meta-invariant (F3).

    `docs/decisions/README.md` says an AD holds "a law an agent can apply without asking", and
    AD-001..AD-005 each carry `binding:` (the `[checks.class]` name the heartbeat runs),
    `subject:`, `waiver:` and `falsifier:`. AD-006 carries none of them — it is a ratified
    direction change with no mechanism, in a corpus where the others are all mechanisms.

    WHAT THE PACK REQUIRES. The shape is not uniform — AD-005 says so itself ("This record is a
    meta-invariant: it is the *rule* that the other records must be bound") and its falsifier is
    checked by doctor's `guards.empty`. So the pack accepts two honest states and refuses a
--- lines 818-828 ---
        return
    defined = set(re.findall(r"def (test_\w+)", "\n".join(p.read_text() for p in tests.glob("test_*.py"))))
    for doc in _docs():
        for name in sorted(set(re.findall(r"`(test_\w+)`", doc.read_text())) - defined):
            f.add("error", "ref.guard", _rel(doc), f"names guard test {name}, which does not exist")
    ledger = DIST / "docs" / "REGRESSION.md"
    if not ledger.exists():
        f.add("error", "ref.guard", "docs/REGRESSION.md", "the regression ledger is missing")
        return
    rows = [r for r in ledger.read_text().splitlines()
            if r.startswith("|") and not set(r) <= set("|-: ")][1:]
