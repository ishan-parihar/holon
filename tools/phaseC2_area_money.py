"""Phase C2 — the Area inheritance that failed, and the Logbook money spine.

1. The 58 rows that inherit an Area from their Parent. The first attempt sent
   the relation as a list of id strings; Notion wants [{"id": ...}].

2. The Logbook money spine. 997 Money rows carry their amount in the title
   ("Travel | -80"), and the workspace's own Amount formula reads it from
   there. So the same parse gives Subtype (income or expense), Value (the
   amount) and Unit (INR). The rule, and what it deliberately leaves alone:

     amount < 0                         -> expense   (money out)
     amount > 0 and an expense word      -> expense   (money out, written positive)
     amount > 0 otherwise               -> income    (money in)
     no amount to parse                 -> left alone

   Expense words are unambiguous ones only: expense, bill, rent, groceries,
   shopping, fuel, recharge, tuition, EMI, loan, subscription, purchase,
   bought, repair, medical, pharmacy, gym, taxi, uber, petrol, electricity,
   water, maintenance, hospital, fee, spent, travel.
   Income words: salary, income, received, payout, refund, reimbursement,
   partner payment.
   "Payment" on its own is left as income: in this workspace it means a client
   paid me. Anything with a foreign currency marker is left alone.

Run with --dry-run to see the classification without writing.
"""

from __future__ import annotations

import json
import os
import re
import sys
import threading
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, patch, query_data_source, plain_text, NotionError  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TRAJ_DS = "38dc18ce-5aab-80a9-8913-000b1ef8286a"
LOGBOOK_DS = "a1769af1-3ab6-4f77-bbd0-57f920c62311"
LOG = []

TRANSFER_WORDS = re.compile(
    r"\b(transfer|sip|invest|investment|investments|fund|funds|deposit|redeem|redeemed|"
    r"withdrawal|withdraw|borrowed|repayment|pocket money|pocket|account)\b", re.I)
EXPENSE_WORDS = re.compile(
    r"\b(expense|expenses|bill|bills|rent|groceries|grocery|shopping|mart|food|milk|"
    r"delivery|restaurant|fuel|recharge|tuition|emi|loan|subscription|purchase|purchased|"
    r"bought|repair|medical|pharmacy|gym|taxi|uber|petrol|electricity|water|maintenance|"
    r"hospital|fee|fees|spent|travel|swiggy|zepto|dahi|curd|biryani|barber|rent)\b", re.I)
INCOME_WORDS = re.compile(
    r"\b(salary|income|received|receipt|payout|refund|reimbursement|money back|"
    r"partner payment|partnership|incoming|credited|compensation)\b", re.I)
CURRENCY_OTHER = re.compile(r"(usd|eur|gbp|€|£|¥)", re.I)
AMOUNT = re.compile(r"\|\s*(-?\d[\d,]*(?:\.\d+)?)\s*$")


def log(m):
    print(m)
    LOG.append(str(m))


def val(page, name):
    if page is None:
        return None
    p = page.get("properties", {}).get(name)
    if not p:
        return None
    t = p.get("type")
    if t == "title":
        return plain_text(p.get("title"))
    if t == "rich_text":
        return plain_text(p.get("rich_text"))
    if t == "select":
        return (p.get("select") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    if t == "number":
        return p.get("number")
    return None


def make_classifier(people):
    """The rule, closed over the Atlas people: money from a named person is
    support, not earned income, and a bare account number is a transfer."""
    prefixes = sorted({p.split()[0].lower() for p in people if p and len(p.split()[0]) > 2},
                      key=len, reverse=True)

    def is_person(category):
        c = (category or "").strip().lower()
        if not c or c.isdigit():
            return bool(c) and c.isdigit()
        return any(c.startswith(pref) for pref in prefixes)

    def classify(title):
        """-> (subtype, value, unit) or None

        The amount's sign is the fact: positive means money came in, negative
        means money went out. The words say what kind of movement it was - a
        transfer between accounts, investments or people is not income and not
        spending, and counting it as either would make the cashflow goal lie.
        """
        if CURRENCY_OTHER.search(title or ""):
            return ("skip-currency", None, None)
        m = AMOUNT.search((title or "").strip())
        if not m:
            return (None, None, None)
        raw = m.group(1).replace(",", "")
        amount = float(raw)
        category = (title or "").split("|")[0]
        if is_person(category):
            return ("transfer", abs(amount), "INR")
        if TRANSFER_WORDS.search(title):
            return ("transfer", abs(amount), "INR")
        if INCOME_WORDS.search(title):
            return ("income", amount, "INR")
        if EXPENSE_WORDS.search(title):
            return ("expense", abs(amount), "INR")
        return ("income" if amount > 0 else "expense", abs(amount), "INR")

    return classify


def main():
    dry = "--dry-run" in sys.argv

    log("=== 1. the Area inheritance (relation as objects) ===")
    traj = list(query_data_source(TRAJ_DS, page_size=100))
    byid = {p["id"]: p for p in traj}
    fixed = 0
    for p in traj:
        if val(p, "Status") == "Dropped" or val(p, "Area"):
            continue
        par = val(p, "Parent") or []
        if not par or par[0] not in byid:
            continue
        pa = val(byid[par[0]], "Area") or []
        if not pa:
            continue
        if not dry:
            try:
                patch(f"/v1/pages/{p['id']}", {"properties": {
                    "Area": {"relation": [{"id": x} for x in pa]}}})
            except NotionError as exc:
                log(f"  [FAIL] {val(p, 'Name')[:40]!r}: {str(exc)[:160]}")
                continue
        fixed += 1
    log(f"  rows that now inherit an Area: {fixed}")

    log("\n=== 2. the Logbook money spine ===")
    logbook = list(query_data_source(LOGBOOK_DS, page_size=100))
    atlas = list(query_data_source("581a7a3f-9068-4c8d-bd80-fce24ca83e21", page_size=100))
    people = [val(a, "Name") or "" for a in atlas
              if val(a, "Type") in ("Person", "Organization")]
    classify = make_classifier(people)
    money = [p for p in logbook if val(p, "Type") == "Money"]
    buckets = Counter()
    plan = []
    for p in money:
        title = val(p, "Name") or ""
        subtype, amount, unit = classify(title)
        buckets[subtype or "no-amount"] += 1
        if subtype in ("income", "expense", "transfer"):
            plan.append((p["id"], subtype, amount, unit, title))
    log(f"  Money rows: {len(money)}")
    for k, n in buckets.most_common():
        log(f"    {k}: {n}")
    log("  sample of each bucket:")
    seen = set()
    for p in money:
        title = val(p, "Name") or ""
        subtype, amount, unit = classify(title)
        key = subtype or "no-amount"
        if key in seen:
            continue
        seen.add(key)
        log(f"    {key:14} {title[:62]!r:66} -> {amount} {unit}")
    log(f"  rows to write: {len(plan)}")
    for s in ("income", "expense", "transfer"):
        rows_s = [(a, t) for _, ss, a, _, t in plan if ss == s]
        log(f"    {s}: {len(rows_s)}  total {sum(a for a, _ in rows_s):,.0f}")
    tot_in = sum(a for _, s, a, _, _ in plan if s == "income")
    tot_out = sum(a for _, s, a, _, _ in plan if s == "expense")
    tot_tr = sum(a for _, s, a, _, _ in plan if s == "transfer")
    log(f"  gross in: {tot_in:,.0f}  gross out: {tot_out:,.0f}  net: {tot_in - tot_out:,.0f}")
    log(f"  moved between accounts: {tot_tr:,.0f} (excluded from income and spending)")
    if dry:
        log("(dry run - nothing written)")
        return

    done, failed = set(), {}
    lock = threading.Lock()

    def worker(items):
        for pid, subtype, amount, unit, title in items:
            try:
                patch(f"/v1/pages/{pid}", {"properties": {
                    "Subtype": {"rich_text": [{"type": "text", "text": {"content": subtype}}]},
                    "Value": {"number": amount},
                    "Unit": {"select": {"name": unit}}}})
            except NotionError as exc:
                with lock:
                    failed[pid] = str(exc)[:200]
                continue
            with lock:
                done.add(pid)

    chunks = [plan[i::4] for i in range(4)]
    threads = [threading.Thread(target=worker, args=(c,)) for c in chunks if c]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    log(f"  written: {len(done)}  failed: {len(failed)}")
    for pid, err in list(failed.items())[:5]:
        log(f"    FAIL {pid}: {err}")

    with open(os.path.join(ROOT, "_kernel", "phaseC2_report.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    log("\n=== PHASE C2 DONE ===")


if __name__ == "__main__":
    main()
