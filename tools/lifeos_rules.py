#!/usr/bin/env python3
"""The rules the Life-OS tools share, in one place.

Three rules were copied into every tool that needed them, and a rule that lives in
four places must change four times:

- **the property readers** (`text_of`, `num_of`, relation ids). The copies had already
  diverged: one returned numbers, booleans and lists, another returned `""` for all
  three, so a field read through the wrong copy silently returned empty.
- **the week rule.** The rollup selected the week with a server-side date filter
  (evaluated in UTC, so every row starting before 05:30 IST fell outside its own week)
  and the filing pass selected it locally. One fact, two rules, two numbers.
- **the money rule.** It lived as a sentence in the Streams table's `Value Means`
  column — "Never summed into Expense or Income" — and as code in one tool. The
  Transfer stream's own instruction was being summed, which is what the verifier now
  refuses to do.

So the rules live here, once. The declaration they read lives in the workspace: the
Streams table's `Money Class` says what each money stream's number is, and the
`Dimension` formula says which world a row lives in. A rule the operator can correct
in a table is a rule; a rule only a tool knows is a secret.
"""

from __future__ import annotations

import datetime as dt
from collections import Counter

# The money classes, and what each one's number means. Kept beside the rule that
# reads them, so a stream with an unknown class is visible rather than silent.
INCOME, EXPENSE, TRANSFER, BALANCE = "income", "expense", "transfer", "balance"
MONEY_CLASSES = (INCOME, EXPENSE, TRANSFER, BALANCE)

# A non-money row's Value is a measure of the thing itself (minutes, kcal, a score),
# never a currency. Summing it is the error this rule exists to prevent.
NON_MONEY = "—"


# ---------------------------------------------------------------------------
# reading the workspace
# ---------------------------------------------------------------------------

def text_of(page, name) -> str:
    """A property as text. One reader, so a code path cannot read a number as text."""
    prop = (page.get("properties") or {}).get(name) or {}
    kind = prop.get("type")
    if kind in ("title", "rich_text"):
        return "".join(x.get("plain_text", "") for x in prop.get(kind, []))
    if kind == "select":
        return (prop.get("select") or {}).get("name") or ""
    if kind == "status":
        return (prop.get("status") or {}).get("name") or ""
    if kind == "formula":
        f = prop.get("formula") or {}
        if f.get("type") == "string":
            return f.get("string") or ""
    return ""


def num_of(page, name):
    prop = (page.get("properties") or {}).get(name) or {}
    kind = prop.get("type")
    if kind == "number":
        return prop.get("number")
    if kind == "formula":
        f = prop.get("formula") or {}
        if f.get("type") == "number":
            return f.get("number")
    return None


def rel_ids(page, name) -> list:
    prop = (page.get("properties") or {}).get(name) or {}
    if prop.get("type") == "relation":
        return [r.get("id") for r in prop.get("relation") or []]
    return []


def stream_class_of(page, stream_class: dict, stream_ids=("Stream",)) -> str:
    """The money class a row carries, from its stream's own declaration.

    A row with no stream, or whose stream declares no class, is `NON_MONEY` — the
    value on it is a measure of the thing, never a currency, and never summed as one.
    """
    for prop in stream_ids:
        for sid in rel_ids(page, prop):
            if sid in stream_class:
                return stream_class[sid]
    return NON_MONEY


def sign_ok(money_class: str, value) -> bool:
    """Whether a value carries the sign its stream's money class declares.

    The unit is the type of the number (AD-004), and the type decides the sign:
    income is money in and reads positive; expense is money out and reads negative;
    a transfer is "sign as written" and may read either way; a balance is a stock
    measured at a time and is never signed by this rule.

    A row with no value is not wrong — it is a row with nothing to read — so it passes.

    WHY THIS EXISTS. The sign used to be read from the row's *title* by the migration
    (`money_value` takes the tail after the last `|`), and the verifier asserted only
    that at least one row was negative — a condition one correct row satisfies no
    matter how many others carry the wrong sign. An expense logged as "Expense | 450"
    therefore kept +450 and was summed as income. The rule belongs to the class, not to
    the title, and it is stated once here so the verifier, the filing pass and the
    rollup all read the same sentence.
    """
    if value is None:
        return True
    if money_class == INCOME:
        return value > 0
    if money_class == EXPENSE:
        return value < 0
    return True   # TRANSFER: sign as written. BALANCE: a stock, unsigned by rule.


def stream_classes(rows) -> dict:
    """{stream id → money class}, read once, used by every tool."""
    out = {}
    for r in rows:
        out[r["id"]] = text_of(r, "Money Class") or NON_MONEY
    return out


def stream_name_map(rows) -> dict:
    return {r["id"]: text_of(r, "Name") for r in rows}


# ---------------------------------------------------------------------------
# the week
# ---------------------------------------------------------------------------

def week_rows(rows, monday: dt.date, sunday: dt.date, *, drop=("Sealed", "Void", "unassigned")):
    """The rows of a week, under ONE rule.

    Local, always: a server-side date filter is evaluated in UTC and drops every row
    that starts before 05:30 IST on the Monday. Measured on 2026-W37: the filter
    returned 27 rows, this rule 29 — a Reels row at 00:00 and a Sleep row at 01:00
    were invisible to their own week.

    Three rows are not in a week, and every tool drops the same three:
    **sealed** (the operator hid it), **void** (the operator withdrew it), and
    **unassigned** (it has no dimension, so it has nowhere to go). The rollup and the
    filing pass used to drop different sets — the rollup only the sealed — and that
    is how one week came to have two numbers, one on the Cadence page and one in the
    reading.
    """
    out = []
    for r in rows:
        raw = ((r.get("properties") or {}).get("Date") or {}).get("date") or {}
        start = raw.get("start")
        if not start:
            continue
        day = dt.date.fromisoformat(start[:10])
        if not (monday <= day <= sunday):
            continue
        if "Sealed" in drop and text_of(r, "Access") == "Sealed":
            continue
        if "Void" in drop and text_of(r, "Status") == "Void":
            continue
        if "unassigned" in drop and (text_of(r, "Dimension") or "unassigned") == "unassigned":
            continue
        out.append(r)
    return out


def week_counts(rows, monday: dt.date, sunday: dt.date) -> dict:
    """The week's rows and what was left out, counted once.

    The two tools that read a week must report the same numbers, so the counts are
    computed here rather than twice.
    """
    in_week = []
    skipped = {"sealed": 0, "void": 0, "unassigned": 0, "no_date": 0}
    for r in rows:
        raw = ((r.get("properties") or {}).get("Date") or {}).get("date") or {}
        start = raw.get("start")
        if not start:
            continue
        day = dt.date.fromisoformat(start[:10])
        if not (monday <= day <= sunday):
            continue
        in_week.append(r)
        if text_of(r, "Access") == "Sealed":
            skipped["sealed"] += 1
        elif text_of(r, "Status") == "Void":
            skipped["void"] += 1
        elif (text_of(r, "Dimension") or "unassigned") == "unassigned":
            skipped["unassigned"] += 1
    eligible = [r for r in in_week
                if not (text_of(r, "Access") == "Sealed" or text_of(r, "Status") == "Void"
                        or (text_of(r, "Dimension") or "unassigned") == "unassigned")]
    skipped["rows"] = len(in_week)
    skipped["eligible"] = len(eligible)
    return {"rows": eligible, "counts": skipped}


def week_bounds(iso_year: int, iso_week: int):
    monday = dt.date.fromisocalendar(iso_year, iso_week, 1)
    return monday, monday + dt.timedelta(days=6)


# ---------------------------------------------------------------------------
# the money
# ---------------------------------------------------------------------------

def money_totals(rows, stream_class: dict, stream_name: dict) -> dict:
    """The week's money, under each stream's own declared rule.

    - **income and expense** are summed with their own signs, because their streams
      say what the sign means: Income "positive = money in", Expense "negative =
      money out".
    - **transfer** is a count and a gross magnitude. A movement is not a gain and not
      a loss, each row is one leg of it, and the sum of the legs is a net — exactly
      what its stream's Value Means forbids ("Never summed into Expense or Income").
    - **balance** is a count and the newest snapshot. Two balances summed is not a
      balance; a balance at a time is.
    - **everything else** is a count. A Practice row's 30 minutes is not a currency
      and must never read as one.
    """
    income = expense = 0.0
    transfers = movements = 0
    balances = []
    other = Counter()
    for r in rows:
        kind = stream_class_of(r, stream_class)
        val = num_of(r, "Value")
        if kind == INCOME:
            income += val or 0.0
        elif kind == EXPENSE:
            expense += val or 0.0
        elif kind == TRANSFER:
            transfers += 1
            movements += abs(val or 0.0)
        elif kind == BALANCE:
            if val is not None:
                day = (((r.get("properties") or {}).get("Date") or {}).get("date") or {}).get("start") or ""
                balances.append((day, val))
        else:
            sids = rel_ids(r, "Stream")
            name = stream_name.get(sids[0], "") if sids else ""
            if val is not None:
                other[(name or "no stream", val)] += 1
    latest = max(balances)[1] if balances else None
    return {"income": income, "expense": expense, "transfers": transfers,
            "movement": movements, "balance": latest, "balance_count": len(balances),
            "other": other}


def money_line(totals: dict) -> str:
    """The week's money as one line, with the basis stated.

    The basis is in the text, not in a comment, because a number without a basis is a
    defect the reader has to re-derive.
    """
    parts = []
    if totals["income"]:
        parts.append(f"in {totals['income']:,.0f}")
    if totals["expense"]:
        parts.append(f"out {abs(totals['expense']):,.0f}")
    if totals["transfers"]:
        parts.append(f"moved between accounts {totals['movement']:,.0f} over "
                     f"{totals['transfers']} rows, one leg each, never a net")
    if totals["balance"] is not None:
        parts.append(f"balance {totals['balance']:,.0f} (latest of "
                     f"{totals['balance_count']} snapshots)")
    if not parts:
        return "money: none"
    return "money: " + " · ".join(parts)
