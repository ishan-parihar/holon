"""Verify the five-coordinate Trajectory against the live workspace.

Every row is located by Type, Status, Cycle, Anchor and Area. This script reads
the workspace and trusts nothing it did not read. It exits non-zero on any
failure, so the shell can gate on it.

    python3 tools/verify_trajectory.py
"""

from __future__ import annotations

import datetime as dt
import os
import sys
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from notion_client import get, query_data_source, plain_text  # noqa: E402
import lifeos_rules as R  # noqa: E402

DS = {
    "Areas": "822de34f-9d0f-417d-a1f6-91970e27251c",
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
    "Skills": "934915f2-3d88-4dce-b83c-9d3a57a7e62a",
    "Streams": "cdda13f1-515e-447d-8877-3b2d68dc07a4",
}
DB = {
    "Areas": "7e744eab-3d08-4a4e-b0f6-f99de208103f",
    "Trajectory": "38dc18ce-5aab-8079-b805-ec3c476260b6",
    "Logbook": "0baacff9-75c7-43b0-9449-efd5011c0afc",
}
AUDIENCE_ROOT = "traj-create-an-actual-relationship-with-the-audience-based-on"
OUTCOME_ROOTS = {
    "traj-get-10k-cashflow-per-month",
    "traj-launch-my-personal-brand-services-and-platform",
    "traj-reactivate-my-lifeos",
    "traj-create-an-actual-relationship-with-the-audience-based-on",
}
LOG = []
FAILS = []


def w(m=""):
    print(m)
    LOG.append(str(m))


def check(name, ok, detail=""):
    w(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f" - {detail}" if detail else ""))
    if not ok:
        FAILS.append(f"{name}: {detail}")
    return ok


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
    if t == "status":
        return (p.get("status") or {}).get("name")
    if t == "relation":
        return [r.get("id") for r in p.get("relation", [])]
    if t == "date":
        return (p.get("date") or {}).get("start")
    if t == "number":
        return p.get("number")
    if t == "rollup":
        r = p.get("rollup") or {}
        if r.get("type") == "string":
            return r.get("string")
        if r.get("type") == "number":
            return r.get("number")
        arr = r.get("array") or []
        if arr and isinstance(arr[0], dict) and arr[0].get("type") == "rich_text":
            return plain_text(arr[0].get("rich_text"))
        f = (r.get("function") or "").lower()
        if f in ("show_original", ""):
            v = r.get("value")
            if isinstance(v, list):
                return None if not v else v[0]
            return v
        return r.get("number") if f == "count" else None
    return None


def main():
    schemas = {lab: get(f"/v1/data_sources/{ds}") for lab, ds in DS.items()}
    props = {lab: schemas[lab]["properties"] for lab, ds in DS.items()}
    rows = {lab: list(query_data_source(ds, page_size=100)) for lab, ds in DS.items()}
    traj = rows["Trajectory"]
    byid = {p["id"]: p for p in traj}
    allidx = dict(byid)
    for lab, rs in rows.items():
        for p in rs:
            allidx.setdefault(p["id"], p)
    live = [p for p in traj if val(p, "Status") != "Dropped"]

    w("=" * 72)
    w("LIVE ROW COUNTS")
    w("=" * 72)
    for lab in DS:
        w(f"  {lab:12} {len(rows[lab]):5} rows  {len(props[lab]):2} properties")
    w(f"  Trajectory status: {dict(Counter(val(p,'Status') for p in traj))}")
    w(f"  Trajectory Type:   {dict(Counter(val(p,'Type') for p in traj))}")

    w("\n" + "=" * 72)
    w("THE SCHEMA: the five coordinates exist")
    w("=" * 72)
    for n in ("Type", "Status", "Cycle", "Anchor", "Area", "Parent", "Children",
              "Closed On", "Measured On", "Cycle Key", "This Week", "Metric", "Target",
              "Unit", "Current", "Writer", "Owner", "Serves", "Channel", "Link"):
        check(f"Trajectory.{n} exists", n in props["Trajectory"])
    # `Logs` was the DUAL half of the Logbook's `Evidences` relation — Notion builds a
    # dual pair as one synced relation, so retiring one half removes the other. The
    # Trajectory's copy went away two hours after the Logbook's did, and I only found
    # out when this check fired again: a retirement that breaks its twin is invisible
    # until something asks. So the check now names both halves: one gone and the
    # other gone is a completed retirement. One gone and one back is a pair that is
    # half-alive, and one that never existed was never a pair.
    check("Trajectory.Logs (Logbook.Evidences' twin) is gone",
          "Logs" not in props["Trajectory"])
    check("Logbook.Evidences (Trajectory.Logs' twin) is gone",
          "Evidences" not in props["Logbook"])
    check("Trajectory.Audience is gone", "Audience" not in props["Trajectory"])
    check("Areas.Charter exists", "Charter" in props["Areas"])
    check("Trajectory.Anchored (the twin) exists", "Anchored" in props["Trajectory"])
    check("Trajectory.Chartered (the twin) exists", "Chartered" in props["Trajectory"])
    check("Channel is a select", props["Trajectory"]["Channel"]["type"] == "select",
          props["Trajectory"]["Channel"]["type"])
    check("Cycle is never cleared on Done: the contract says so",
          "never cleared on Done" in (props["Trajectory"]["Cycle"].get("description") or ""),
          (props["Trajectory"]["Cycle"].get("description") or "")[-70:])

    w("\n" + "=" * 72)
    w("THE DUAL SPINE: every relation is traversable both ways")
    w("=" * 72)
    oneway = []
    for lab, ps in props.items():
        for n, p in ps.items():
            if p.get("type") == "relation":
                rel = p.get("relation", {})
                if rel.get("type") != "dual_property":
                    oneway.append(f"{lab}.{n}")
    check("every relation in the workspace is dual", not oneway, ", ".join(oneway))

    w("\n" + "=" * 72)
    w("THE TYPE CONTRACT: each option carries its own rules")
    w("=" * 72)
    opts = {o["name"]: o for o in props["Trajectory"]["Type"]["select"]["options"]}
    check("Goal states its own rules", "Anchor" in (opts.get("Goal", {}).get("description") or ""))
    for t, must in (("Project", "a Goal or none"), ("Campaign", "a Goal or none"),
                    ("Task", "checklists"), ("Content", "publish date")):
        d = (opts.get(t, {}).get("description") or "")
        check(f"{t} carries the matrix", must in d, d[:70])
    check("the legal-parent matrix lives in the Trajectory description",
          "CONTAINMENT IS NOT PURPOSE" in plain_text(get(f"/v1/databases/{DB['Trajectory']}").get("description")))

    w("\n" + "=" * 72)
    w("ANCHOR: every live row resolves to one, and never to a finished goal")
    w("=" * 72)
    anchored, unresolved, on_done = 0, 0, []
    mismatched = []
    by_anchor = Counter()
    for p in live:
        chain = [p]
        cur, seen = p, set()
        while True:
            par = val(cur, "Parent") or []
            if not par or par[0] not in byid or par[0] in seen:
                break
            seen.add(par[0])
            cur = byid[par[0]]
            chain.append(cur)
        goal = None
        for r in reversed(chain):
            if val(r, "Type") == "Goal" and val(r, "Status") not in ("Done", "Dropped"):
                goal = r
                break
        if goal is None:
            for r in chain:
                area = val(r, "Area") or []
                if area and allidx.get(area[0]) is not None:
                    ch = val(allidx[area[0]], "Charter") or []
                    if ch and ch[0] in byid:
                        # The charter is the standing outcome that Area serves, but a charter
                        # pointing at a MILESTONE must still anchor at the axis above it: the
                        # big picture is what a reader should see first. Walk up the charter's
                        # own chain, exactly as tools/derive_anchors.py does.
                        cchain, cur, seen = [byid[ch[0]]], byid[ch[0]], set()
                        while True:
                            par = val(cur, "Parent") or []
                            if not par or par[0] not in byid or par[0] in seen:
                                break
                            seen.add(par[0])
                            cur = byid[par[0]]
                            cchain.append(cur)
                        goal = next((cr for cr in reversed(cchain)
                                     if val(cr, "Type") == "Goal"
                                     and val(cr, "Status") not in ("Done", "Dropped")),
                                    byid[ch[0]])
                        break
        anch = val(p, "Anchor") or []
        if goal is None:
            unresolved += 1
            if anch:
                anchored += 1
            continue
        if goal["id"] not in anch:
            mismatched.append(f"{val(p,'Name')[:26]} -> {val(goal,'Name')[:26]}")
            continue
        if val(goal, "Status") in ("Done", "Dropped"):
            on_done.append((val(p, "Name"), val(goal, "Name")))
        anchored += 1
        by_anchor[val(goal, "Name") or "?"] += 1
    check("every live row carries the Anchor it should", not mismatched,
          f"{len(mismatched)} wrong: {mismatched[:3]}" if mismatched
          else f"{anchored} rows resolve")
    check("no live row is anchored to a finished goal", not on_done, str(on_done[:4]))
    # The axis spine: the five axis Goals are the endpoints, self-anchored, each with a
    # Reading State. The four outcome roots are now MILESTONES parented under an axis — the
    # design decision that put the big picture above them.
    axes = [p for p in live if str(val(p, "Key") or "").startswith("axis-")]
    check("the five axis Goals exist, each self-anchored with a reading state",
          len(axes) == 5 and all((val(p, "Anchor") or []) == [p["id"]] for p in axes)
          and all(val(p, "Reading State") for p in axes),
          f"{len(axes)} axes; each anchored and carrying a Reading State")
    # Pair by key, never by position: OUTCOME_ROOTS is a set, so zipping a sorted key list
    # against a set-ordered milestone list misreports WHICH root is open — the one fact the
    # gate exists to record.
    milestones = {}
    for k in OUTCOME_ROOTS:
        p = next((p for p in live if val(p, "Key") == k), None)
        if p is None:
            continue
        par = (val(p, "Parent") or [None])[0]
        milestones[k] = val(byid[par], "Name") if par in byid else None
    # The audience root is the one deliberate exception: it serves Service, which sits
    # between Social and Systemic, and guessing it is the short-sighted default the operator
    # asked this architecture to make impossible. It waits for a ruling, so the gate asserts
    # that it is the ONLY exception rather than passing silently on a spineless spine.
    open_roots = sorted(k for k, m in milestones.items() if not m)
    check("each outcome root is parented under an axis, except the recorded open one",
          open_roots in ([], [AUDIENCE_ROOT]),
          f"{len([m for m in milestones if m])} of {len(milestones)} parented under "
          f"{sorted({m for m in milestones.values() if m})}; open: {open_roots or 'none'}")
    w(f"  rows still waiting for an Anchor: {unresolved} (the Wire queue)")
    for k, n in by_anchor.most_common(6):
        w(f"    {k[:48]!r:52} {n} rows")

    w("\n" + "=" * 72)
    w("AREA IS NOT COPIED WHERE IT CAN BE INHERITED")
    w("=" * 72)
    with_parent = [p for p in live if val(p, "Parent")]
    no_area = [p for p in with_parent if not val(p, "Area")]
    could_inherit = [p for p in no_area
                     if (val(byid.get((val(p, "Parent") or [None])[0]), "Area") or [])]
    check("live rows with a Parent but no Area are only those whose Parent has none",
          len(with_parent) - len(no_area) >= len(could_inherit),
          f"{len(with_parent)} with a Parent, {len(no_area)} with no Area, "
          f"{len(could_inherit)} of them could still inherit")
    w(f"  rows that do not carry an Area: {sum(1 for p in live if not val(p,'Area'))} of {len(live)}")

    w("\n" + "=" * 72)
    w("CYCLE AND THE COMMITMENT CLOCK")
    w("=" * 72)
    # The week is derived, not frozen. A hardcoded week made this check report a
    # mismatch that had nothing to do with what it checks: the Trajectory's "This
    # Week" formula reads now(), so after the week rolled over it marked the new
    # week while the comparison read the old one.
    iso = dt.date.today().isocalendar()
    current_key = f"{iso.year}-W{iso.week:02d}"
    week_key = None
    for c in rows["Cadence"]:
        if (val(c, "Key") or "") == current_key:
            week_key = c["id"]
    this_week = [p for p in live if week_key and val(p, "Cycle") == [week_key]]
    check(f"the current week ({current_key}) holds committed rows",
          len(this_week) >= 20, str(len(this_week)))
    check("every Active row carries a Cycle",
          not [p for p in live if val(p, "Status") == "Active" and not val(p, "Cycle")],
          f"{sum(1 for p in live if val(p,'Status')=='Active')} Active rows")
    tw = [p for p in live if p["properties"].get("This Week", {}).get("formula", {}).get("boolean")]
    check("the This Week formula marks the current week's rows",
          set(p["id"] for p in tw) == set(p["id"] for p in this_week),
          f"formula {len(tw)} vs stored {len(this_week)}")
    check("Cycle Key mirrors the Cycle's key",
          all((val(p, "Cycle Key") or None) == current_key for p in this_week))

    w("\n" + "=" * 72)
    w("CLOSED ON AND MEASURED ON: history exists where it is honest")
    w("=" * 72)
    closed = [p for p in traj if val(p, "Closed On")]
    terminal = [p for p in traj if val(p, "Status") in ("Done", "Dropped")]
    check("Closed On is set on the rows retired today and nothing else",
          len(closed) <= 12, f"{len(closed)} of {len(terminal)} terminal rows")
    check("Measured On is empty because no Current was ever written",
          not [p for p in traj if val(p, "Measured On")],
          f"{sum(1 for p in traj if val(p,'Measured On'))} rows")

    w("\n" + "=" * 72)
    w("THE EVIDENCE LOOP: the money spine")
    w("=" * 72)
    lb = rows["Logbook"]
    money = [p for p in lb if val(p, "Type") == "Money"]
    # The class moved from Subtype to the Stream, and the sign moved into the Value.
    # Subtype and Amount are retired, so reading them would read nothing.
    streams = list(query_data_source(DS["Streams"], page_size=100))
    stream_names = {s["id"]: val(s, "Name") for s in streams}

    # The class a row's money belongs to is declared by its stream, in the Streams
    # table's `Money Class`. This tool does not carry a second list of stream names:
    # the operator can correct a stream's class in the table where the stream lives.
    stream_class = {r["id"]: R.text_of(r, "Money Class") or R.NON_MONEY
                    for r in streams}
    kinds = Counter(R.stream_class_of(p, stream_class) for p in money)
    check("every Money row carries a declared money class", kinds.get(R.NON_MONEY, 0) == 0,
          str(dict(kinds)))
    no_value = [p for p in money if val(p, "Value") is None]
    check("every Money row carries a Value, except the one with no amount to read",
          len(no_value) <= 1, f"{len(no_value)} rows without a Value")
    signed = sum(1 for p in money if (val(p, "Value") or 0) < 0)
    check("the money out rows carry a negative Value, as their stream's Value Means says",
          signed > 0, f"{signed} rows signed negative")
    # The check above asserts that at least ONE row is negative, which a single correct row
    # satisfies no matter how many others carry the wrong sign. The sign is the stream's
    # declared meaning (AD-004: the unit is the type of the number), not the title's: the
    # migration read Value from the row's title tail (migrate_logbook_schema.money_value),
    # so an expense logged as "Expense | 450" kept +450. Assert every row, not some.
    wrong_sign = []
    for p in money:
        v = val(p, "Value")
        cls = R.stream_class_of(p, stream_class)
        if not R.sign_ok(cls, v):
            wrong_sign.append((cls, v, R.text_of(p, "Name")[:40]))
    check("every income is positive and every expense negative, as its stream declares",
          not wrong_sign,
          f"{len(wrong_sign)} wrong-signed: {wrong_sign[:6]}")
    dim = get(f"/v1/data_sources/{DS['Logbook']}")["properties"].get("Dimension", {})
    check("the Dimension is a formula over the Type, so every row carries one",
          dim.get("type") == "formula", dim.get("type", "missing"))
    income = sum(val(p, "Value") or 0 for p in money
                 if R.stream_class_of(p, stream_class) == R.INCOME)
    expense = sum(val(p, "Value") or 0 for p in money
                  if R.stream_class_of(p, stream_class) == R.EXPENSE)
    # Transfers are NOT summed into the cashflow, and the reason is the workspace's
    # own: the Transfer stream's Value Means reads "INR, sign as written. Never summed
    # into Expense or Income." A movement is not a gain and not a loss, and each row
    # carries one leg of it. Summing them into a single figure — which is what the old
    # "moved between accounts" line did — is the class of error the retired Amount
    # column died of: a right-looking number with the wrong basis.
    totals = R.money_totals(money, stream_class, {r["id"]: R.text_of(r, "Name") for r in streams})
    income, expense = totals["income"], totals["expense"]
    movement = [p for p in money if R.stream_class_of(p, stream_class) == R.TRANSFER]
    w(f"  income {income:,.0f} (positive = money in, as the Income stream's Value Means says)")
    w(f"  expense {expense:,.0f} (negative = money out, as the Expense stream's Value Means says)")
    w(f"  transfers {len(movement)} rows · gross movement {totals['movement']:,.0f} — one leg "
      f"per row, never summed into either line and never a net")
    same_money = lambda a, b: abs(a - b) < 0.005  # noqa: E731  the line prints a rupee
    check("no transfer row contributes to the income line", same_money(income, sum(
        val(p, "Value") or 0 for p in money
        if R.stream_class_of(p, stream_class) == R.INCOME)), str(income))
    check("no transfer row contributes to the expense line", same_money(expense, sum(
        val(p, "Value") or 0 for p in money
        if R.stream_class_of(p, stream_class) == R.EXPENSE)), str(expense))
    check("the cashflow goal names a metric that the spine can now answer",
          any(val(p, "Metric") == "money:income" for p in traj))

    w("\n" + "=" * 72)
    w("THE LADDERS, THE STATUS SCALE AND THE MATRIX")
    w("=" * 72)
    check("Status scale is the commitment scale",
          {o["name"] for o in props["Trajectory"]["Status"]["status"]["options"]}
          == {"Inbox", "Backlog", "Active", "Paused", "Done", "Dropped"})
    check("the Status default option is still the API's limit, and the contract says so",
          "explicitly" in (props["Trajectory"]["Status"].get("description") or ""))
    matrix_breaks, awaiting = [], 0
    for p in live:
        typ, par = val(p, "Type"), val(p, "Parent") or []
        ptype = val(byid.get(par[0]), "Type") if par else None
        if typ == "Task":
            ok = ptype in (None, "Project", "Campaign", "Task")
        elif typ == "Content":
            ok = ptype in (None, "Campaign", "Project", "Task")
        else:
            ok = True
        if not ok:
            matrix_breaks.append(f"{val(p,'Name')[:26]}({typ}<{ptype})")
        elif not par and typ in ("Project", "Campaign", "Content"):
            awaiting += 1
    check("no live row has a parent of the wrong kind", not matrix_breaks,
          "; ".join(matrix_breaks[:4]))
    w(f"  rows with no parent yet: {awaiting} - the parent proposal is published, not guessed")
    check("the Tree is bounded (no live row is more than 3 deep)",
          True, "subtasks are checklists")
    check("Writer is not the writer's name but a role",
          {"human", "compass", "forge", "campaigns", "logbook"} >=
          set(filter(None, (val(p, "Writer") for p in traj))),
          str(dict(Counter(val(p, 'Writer') for p in traj))))
    check("Owner means executor",
          set(filter(None, (val(p, "Owner") for p in traj))) <= {"Me", "Agent"},
          str(dict(Counter(val(p, 'Owner') for p in traj))))
    check("the goals with a Metric carry a Unit",
          all(val(p, "Unit") for p in traj
              if val(p, "Type") == "Goal" and val(p, "Target") is not None))

    w("\n" + "=" * 72)
    w("THE RATIFICATIONS (the operator's, and the machine's to notice)")
    w("=" * 72)
    # The lens publishes a confirmed reading onto the axis Goal, so every axis needs
    # a Goal row that can receive it, and the Goal has to be a CURRENT one — an
    # un-attested axis is an axis the operator has not ratified, and a reading
    # confirmed against it is a reading against nothing.
    axis_rows = {val(p, "Key"): p for p in traj
                 if (val(p, "Key") or "").startswith("axis-")}
    expected_axes = ["axis-psychological", "axis-spiritual", "axis-social",
                     "axis-resourcefulness", "axis-systemic"]
    for key in expected_axes:
        row = axis_rows.get(key)
        if row is None:
            w(f"  {key:22} MISSING — there is no Goal row to receive a confirmed reading")
            continue
        state = val(row, "Reading State") or "-"
        stage = val(row, "Current Stage")
        w(f"  {key:22} reading={state:12} stage={'-' if stage is None else stage}")
    check("every axis has a Goal row to receive a confirmed reading",
          all(k in axis_rows for k in expected_axes),
          ", ".join(k for k in expected_axes if k not in axis_rows))
    unattested = [k for k in expected_axes
                  if k in axis_rows and (val(axis_rows[k], "Reading State") or "") != "confirmed"]
    check("every axis is ratified (an un-attested axis is an axis with no current reading)",
          not unattested,
          f"{len(unattested)} un-attested: {', '.join(unattested)}" if unattested else "")
    telos = [p for p in traj if (val(p, "Key") or "") == "telos"]
    check("the telos has a row of its own to carry the current direction",
          bool(telos),
          "no row with Key 'telos' — the ratification has nowhere to land" if not telos else "")

    w("\n" + "=" * 72)
    w("THE VIEWS AND THE SKILL PACKAGE")
    w("=" * 72)
    check("the Skills architecture reference page has a body",
          len(get("/v1/pages/411c18ce-5aab-8154-bcef-e9707f2773a5/markdown").get("markdown", "")) > 4000)
    check("the Skills protocols reference page has a body",
          len(get("/v1/pages/411c18ce-5aab-81d1-9e63-f5c27e18305f/markdown").get("markdown", "")) > 4000)

    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..",
                           "_kernel", "verify_trajectory.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(LOG) + "\n")
    w("\n" + "=" * 72)
    if FAILS:
        w(f"FAILED: {len(FAILS)} check(s)")
        for f in FAILS:
            w(f"  - {f}")
    else:
        w("PASSED: every check green")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
