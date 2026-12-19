"""Phase 7 executive web panes for `adapters/web/holon_web.py`.

Pure stdlib OpenUI `Program` builders over `holon.ux.views`:
- `board`      — Executive Delta Scorecard, D-XX decisions, prompt copy box, FYI, Minutes
- `objectives` — Per-venture AlignmentScore, tree, 5-check gap matrix, process report
- `permits`    — External-action contracts, $0.00 spend badge, rate bars, Revoke, gate queue
- `leverage`   — Autonomy Leverage %, 60/25/15 lane quota, immune clusters, N-ops, trials, kernel gate
- `topology`   — Repo cards, shard durability, disk %, janitor drift, harness matrix
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import parse_qs

try:
    from holon.ux import views as _views
except ModuleNotFoundError:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from holon.ux import views as _views

try:
    from emitter import Program, num, short
except ModuleNotFoundError:  # pragma: no cover
    from adapters.web.emitter import Program, num, short

EXEC_PAGE_NAMES = ("board", "objectives", "permits", "leverage", "topology")


def _blast_variant(level: str) -> str:
    lv = str(level or "").lower()
    if lv in ("high", "critical", "error", "revoked", "rolled_back"):
        return "danger"
    if lv in ("medium", "warn", "warning", "pending", "draft"):
        return "warning"
    if lv in ("low", "ok", "active", "approved", "graduated", "passed", "promoted"):
        return "success"
    return "neutral"


def _legacy_card(p: Program, title: str, data: dict) -> list[str]:
    hint = str(data.get("legacy_hint") or "Multi-repo layout is not active yet.")
    return [
        p.card([
            p.tag(f"layout: {data.get('layout_mode', 'legacy_single')}", "warning"),
            p.callout("info", "Legacy single-repo layout", hint),
        ], title=title)
    ]


def build_board(home: Path, qs: str = "") -> tuple[str, dict, dict]:
    data = _views.board_overview(home)
    p = Program()
    if data.get("layout_mode") != "multi_repo":
        kids = _legacy_card(p, "Boardroom", data)
        return p.render(kids), p.actions, data

    kids: list[str] = []
    lp = data.get("latest_pack") or {}
    pack_id = str(lp.get("pack_id") or "")
    sc = lp.get("scorecard") or {}
    lev = lp.get("leverage") or {}

    header_bits = [
        p.tag(f"Pack: {pack_id or 'none'}", "info" if pack_id else "warning"),
        p.tag(f"Pending decisions: {data.get('pending_decisions', 0)}",
              "warning" if data.get("pending_decisions") else "success"),
        p.tag(f"Autonomy Leverage: {lev.get('leverage_pct', 0)}%", "success"),
        p.button("Generate Pack", ["board", "pack"], confirm=False),
    ]
    summary_items = [
        ("Board Pack Path", str(data.get("board_pack_path") or "(none yet)")),
        ("Boardroom Prompt Command", str(data.get("prompt_cmd") or "holon board pack")),
        ("Runs (window)", str(sc.get("runs", 0))),
        ("Cost USD", f"${float(sc.get('cost_usd', 0.0) or 0.0):.4f}"),
    ]
    kids.append(p.card([
        *header_bits,
        p.list_block(summary_items),
        p.callout("info", "Boardroom Prompt",
                  f"Launch Boardroom session with: {data.get('prompt_cmd') or 'holon board pack'}"),
    ], title="Boardroom · Executive Delta Scorecard"))

    dq = data.get("decision_queue") or []
    if dq:
        d_rows = []
        d_btns = []
        for item in dq[:25]:
            did = str(item.get("id") or "")
            st = str(item.get("status") or "pending")
            br = str(item.get("blast_radius") or "medium")
            d_rows.append({
                "id": did,
                "repo": short(item.get("repo") or "", 28),
                "kind": short(item.get("kind") or "", 28),
                "blast": br,
                "hits": num(item.get("hit_count", 1)),
                "status": st,
                "summary": short(item.get("summary") or "", 140),
            })
            if st == "pending" and pack_id and did:
                target = f"{pack_id}:{did}"
                d_btns.append(p.buttons([
                    (f"Approve {did}", ["board", "decide", target, "approve"], False),
                    (f"Defer {did}", ["board", "decide", target, "defer"], False),
                    (f"Reject {did}", ["board", "decide", target, "reject"], True),
                ]))
        kids.append(p.card([
            p.table([
                ("ID", "id"), ("Repo", "repo"), ("Kind", "kind"),
                ("Blast", "blast"), ("Hits", "hits"), ("Status", "status"), ("Summary", "summary"),
            ], d_rows),
            *d_btns[:10],
        ], title="Decision Queue (Human-Gated)"))
    else:
        kids.append(p.card([p.callout("success", "Queue clear", "No human-gated decisions waiting.")],
                           title="Decision Queue (Human-Gated)"))

    fyi = data.get("autonomous_fyi") or []
    fyi_items = [(short(str(x.get("kind") or "fyi"), 28),
                  short(str(x.get("summary") or x), 160))
                 if isinstance(x, dict) else ("fyi", short(str(x), 160))
                 for x in fyi[:20]]
    kids.append(p.card([
        p.list_block(fyi_items) if fyi_items else p.text("No autonomous changes recorded in latest pack.")
    ], title="Autonomous Changes FYI"))

    mins = str(data.get("minutes_tail") or "").strip()
    kids.append(p.card([
        p.text(mins if mins else "No BOARD_MINUTES.md yet.", limit=1800)
    ], title="Previous Board Minutes (tail)"))

    return p.render(kids), p.actions, data


def build_objectives(home: Path, qs: str = "") -> tuple[str, dict, dict]:
    params = parse_qs(qs)
    venture = (params.get("dept") or params.get("venture") or [""])[0].strip() or None
    data = _views.objectives_and_gaps(home, venture=venture)
    p = Program()
    if data.get("layout_mode") != "multi_repo":
        kids = _legacy_card(p, "Objectives & Gaps", data)
        return p.render(kids), p.actions, data

    kids: list[str] = []
    overall = data.get("overall_score")
    scores = data.get("alignment_scores") or {}
    gc = data.get("gap_counts") or {}
    kids.append(p.card([
        p.tag(f"Overall Alignment: {overall if overall is not None else 'n/a'}/100",
              "success" if (overall or 0) >= 80 else "warning"),
        *[p.tag(f"{k}: {v}", "danger" if v and k in ("GAP_COVERAGE", "GAP_GUARD") else ("warning" if v else "success"))
          for k, v in gc.items()],
    ], title="Objectives & 5-Check Gap Matrix"))

    s_rows = []
    for name, sc in sorted(scores.items()):
        s_rows.append({
            "repo": name,
            "overall": num(sc.get("overall", 0)),
            "coverage": num(sc.get("coverage", 0)),
            "smart": num(sc.get("smart_clarity", 0)),
            "guard": num(sc.get("guard_coverage", 0)),
            "orphan": num(sc.get("zero_orphan", 0)),
        })
    if s_rows:
        kids.append(p.card([
            p.table([
                ("Repo", "repo"), ("Score", "overall"), ("Coverage", "coverage"),
                ("SMART", "smart"), ("Guards", "guard"), ("Zero-Orphan", "orphan"),
            ], s_rows)
        ], title="Alignment Scores"))

    tree_txt = str(data.get("tree_text") or "").strip()
    kids.append(p.card([
        p.text(tree_txt if tree_txt else "No objectives loaded.", limit=3200)
    ], title="Objective Tree (IN/OB → P → AD/G/KPI/RK)"))

    findings = data.get("findings") or []
    f_rows = [{
        "code": str(f.get("code") or ""),
        "sev": str(f.get("severity") or ""),
        "repo": str(f.get("repo") or ""),
        "entity": str(f.get("entity_id") or ""),
        "owner": str(f.get("owner_altitude") or ""),
        "message": short(str(f.get("message") or ""), 150),
    } for f in findings[:40]]
    kids.append(p.card([
        p.table([
            ("Code", "code"), ("Severity", "sev"), ("Repo", "repo"),
            ("Entity", "entity"), ("Owner", "owner"), ("Finding", "message"),
        ], f_rows) if f_rows else p.callout("success", "No gaps", "All 5 checks passed cleanly.")
    ], title="Gap Findings"))

    procs = data.get("processes") or []
    if procs:
        p_rows = [{
            "id": str(pr.get("id") or ""),
            "repo": str(pr.get("repo") or ""),
            "lane": str(pr.get("lane") or ""),
            "state": str(pr.get("state") or ""),
            "ea": str(pr.get("external_action_clause") or "internal"),
            "owner": str(pr.get("owner_role") or ""),
        } for pr in procs[:40]]
        kids.append(p.card([
            p.table([
                ("Process", "id"), ("Repo", "repo"), ("Lane", "lane"),
                ("State", "state"), ("External Action", "ea"), ("Owner", "owner"),
            ], p_rows)
        ], title="Process-Level Reporting"))

    return p.render(kids), p.actions, data


def build_permits(home: Path, qs: str = "") -> tuple[str, dict, dict]:
    data = _views.permits_overview(home)
    p = Program()
    if data.get("layout_mode") != "multi_repo":
        kids = _legacy_card(p, "Permits & External Actions", data)
        return p.render(kids), p.actions, data

    sm = data.get("summary") or {}
    kids: list[str] = [
        p.card([
            p.tag(f"Active EA: {sm.get('active_clauses', 0)}", "success"),
            p.tag(f"Draft EA: {sm.get('draft_clauses', 0)}", "warning"),
            p.tag(f"Revoked EA: {sm.get('revoked_clauses', 0)}", "danger" if sm.get("revoked_clauses") else "neutral"),
            p.tag(f"Pending Gates: {sm.get('pending_gates', 0)}", "warning" if sm.get("pending_gates") else "success"),
            p.tag("$0.00 default cap", "info"),
        ], title="External-Action Permits & Spend Policy")
    ]

    clause_rows = []
    revoke_btns = []
    for repo in (data.get("repos") or []):
        rname = str(repo.get("repo") or "")
        for cl in (repo.get("clauses") or []):
            cid = str(cl.get("id") or "")
            st = str(cl.get("status") or "draft")
            limit = int(cl.get("max_per_day") or 0)
            used = int(cl.get("used_today") or 0)
            clause_rows.append({
                "repo": rname,
                "clause": cid,
                "channel": str(cl.get("channel") or ""),
                "status": st,
                "spend": f"${float(cl.get('max_spend_usd') or 0.0):.2f}",
                "meter": f"{used}/{limit}" if limit else f"{used}/unlimited",
                "signed": "yes" if cl.get("has_signature") else "NO",
            })
            if st == "active":
                revoke_btns.append(
                    p.button(f"Revoke {rname}:{cid}", ["permit", "revoke", f"{rname}:{cid}"],
                             confirm=True)
                )
    kids.append(p.card([
        p.table([
            ("Repo", "repo"), ("Clause", "clause"), ("Channel", "channel"),
            ("Status", "status"), ("Spend Cap", "spend"), ("Daily Meter", "meter"), ("Signed", "signed"),
        ], clause_rows) if clause_rows else p.text("No external-action clauses declared yet."),
        *revoke_btns[:10],
    ], title="EA Clauses & Daily Meters"))

    audit = data.get("audit_findings") or []
    if audit:
        a_rows = [{
            "code": str(a.get("code") or ""),
            "sev": str(a.get("severity") or ""),
            "repo": str(a.get("repo") or ""),
            "target": str(a.get("target_id") or ""),
            "message": short(str(a.get("message") or ""), 150),
        } for a in audit[:30]]
        kids.append(p.card([
            p.table([("Code", "code"), ("Severity", "sev"), ("Repo", "repo"),
                     ("Target", "target"), ("Detail", "message")], a_rows)
        ], title="Contract Audit & Outbound Warnings"))

    gates = data.get("gate_requests") or []
    g_rows = [{
        "id": str(g.get("id") or ""),
        "repo": str(g.get("repo") or ""),
        "reason": str(g.get("reason_code") or ""),
        "hits": num(g.get("hit_count", 1)),
        "status": str(g.get("status") or ""),
        "summary": short(str(g.get("summary") or ""), 130),
    } for g in gates[:30]]
    kids.append(p.card([
        p.table([("ID", "id"), ("Repo", "repo"), ("Reason", "reason"),
                 ("Hits", "hits"), ("Status", "status"), ("Summary", "summary")], g_rows)
        if g_rows else p.callout("success", "No blocked actions", "Deduplicated board_gate_requests queue is empty.")
    ], title="Deduplicated Board Gate Queue"))

    return p.render(kids), p.actions, data


def build_leverage(home: Path, qs: str = "") -> tuple[str, dict, dict]:
    data = _views.evolution_and_leverage(home)
    p = Program()
    lev = data.get("leverage") or {}
    lq = data.get("lane_quota") or {}
    imm = data.get("immune") or {}
    evo = data.get("evolution") or {}
    crys = data.get("crystallization") or {}
    muts = data.get("kernel_mutations") or []

    det_pct = float(lev.get("leverage_pct") or 0.0)
    ag_pct = round(max(0.0, 100.0 - det_pct), 1)
    kids: list[str] = [
        p.card([
            p.tag(f"Deterministic: {det_pct}%", "success"),
            p.tag(f"Agentic: {ag_pct}%", "info"),
            p.tag(f"Tokens Saved: {num(lev.get('est_tokens_saved', 0))}", "success"),
            p.tag(f"Cost Saved: ${float(lev.get('est_cost_saved_usd', 0.0) or 0.0):.2f}", "success"),
            p.tag(f"Quota: {lq.get('operational_min_pct', 60)}/{lq.get('immune_max_pct', 25)}/{lq.get('evolution_min_pct', 15)}", "neutral"),
            p.hbar(["Deterministic %", "Agentic %"], [det_pct, ag_pct], series_name="share"),
        ], title="Autonomy Leverage Ratio & Lane Quota (Op/Imm/Evo)")
    ]

    clusters = imm.get("cross_venture_clusters") or []
    inc_rows = [{
        "id": str(i.get("id") or ""),
        "repo": str(i.get("repo") or ""),
        "class": str(i.get("failure_class") or ""),
        "status": str(i.get("status") or ""),
        "hits": num(i.get("hit_count", 1)),
        "owner": str(i.get("owner_altitude") or ""),
    } for i in (imm.get("incidents") or [])[:25]]
    kids.append(p.card([
        p.tag(f"Open: {imm.get('open_count', 0)}", "warning" if imm.get("open_count") else "success"),
        p.tag(f"Suppressed: {imm.get('suppressed_count', 0)}", "neutral"),
        p.tag(f"Cross-venture clusters: {len(clusters)}", "danger" if clusters else "success"),
        p.table([("ID", "id"), ("Repo", "repo"), ("Class", "class"),
                 ("Status", "status"), ("Hits", "hits"), ("Owner", "owner")], inc_rows)
        if inc_rows else p.text("No immune incidents recorded."),
    ], title="Fingerprinted Immune Incidents"))

    due_rows = [{
        "altitude": str(d.get("altitude") or ""),
        "scope": str(d.get("scope_id") or ""),
        "reason": str(d.get("reason") or ""),
        "mode": str(d.get("mode") or ""),
        "priority": str(d.get("priority") or ""),
    } for d in (evo.get("due") or [])[:25]]
    kids.append(p.card([
        p.tag(f"Scopes: {evo.get('scopes_count', 0)}", "info"),
        p.tag(f"Due now: {evo.get('due_count', 0)}", "warning" if evo.get("due_count") else "success"),
        p.table([("Altitude", "altitude"), ("Scope", "scope"), ("Reason", "reason"),
                 ("Mode", "mode"), ("Priority", "priority")], due_rows)
        if due_rows else p.text("No evolution reviews due."),
    ], title="N-Ops Evolution Due Matrix"))

    by_st = crys.get("by_status") or {}
    c_items = [(k, str(v)) for k, v in by_st.items()]
    kids.append(p.card([
        p.list_block(c_items),
    ], title="Crystallization Funnel"))

    m_rows = [{
        "id": str(m.get("id") or ""),
        "status": str(m.get("status") or ""),
        "tag": str(m.get("rollback_tag") or ""),
        "branch": str(m.get("branch") or ""),
        "reason": short(str(m.get("reason") or ""), 120),
    } for m in muts[:20]]
    kids.append(p.card([
        p.table([("Mutation", "id"), ("Status", "status"), ("Rollback Tag", "tag"),
                 ("Branch", "branch"), ("Reason", "reason")], m_rows)
        if m_rows else p.text("No CEO kernel mutations recorded yet.")
    ], title="CEO Constitutional Kernel Gate"))

    return p.render(kids), p.actions, data


def build_topology(home: Path, qs: str = "") -> tuple[str, dict, dict]:
    data = _views.workspace_health(home)
    p = Program()
    disk = data.get("disk") or {}
    d_st = str(disk.get("status") or "unknown")
    jan = data.get("janitor") or {}

    kids: list[str] = [
        p.card([
            p.tag(f"layout: {data.get('layout_mode', 'unknown')}",
                  "success" if data.get("layout_mode") == "multi_repo" else "warning"),
            p.tag(f"Disk Free: {disk.get('free_pct')}%",
                  "success" if d_st == "ok" else ("warning" if d_st == "warn" else "danger")),
            p.tag(f"Janitor Drift: {jan.get('total_findings', 0)}",
                  "warning" if jan.get("total_findings") else "success"),
            p.button("Refresh Janitor Scan", ["janitor", "scan"], confirm=False),
        ], title="Workspace Topology & Host Health")
    ]

    r_rows = [{
        "group": str(r.get("group") or ""),
        "name": str(r.get("name") or ""),
        "git": "yes" if r.get("is_git") else "NO",
        "state": f"dirty ({r.get('dirty_count', 0)})" if r.get("dirty") else "clean",
        "blobs": str(len(r.get("oversized_blobs") or [])),
        "secrets": str(len(r.get("secret_hits") or [])),
    } for r in (data.get("repos") or [])]
    kids.append(p.card([
        p.table([("Group", "group"), ("Repo", "name"), ("Git", "git"),
                 ("State", "state"), (">5MB Blobs", "blobs"), ("Secret Flags", "secrets")], r_rows)
        if r_rows else p.text("No multi-repo entries detected yet.")
    ], title="Git Repositories"))

    s_rows = [{
        "db": Path(str(s.get("path") or "")).name,
        "size_mb": f"{float(s.get('size_bytes') or 0) / (1024 * 1024):.2f}",
        "journal": str(s.get("journal_mode") or "?"),
        "sync": str(s.get("synchronous") if s.get("synchronous") is not None else "?"),
        "timeout": str(s.get("busy_timeout") if s.get("busy_timeout") is not None else "?"),
    } for s in (data.get("shards") or [])]
    kids.append(p.card([
        p.table([("Shard", "db"), ("MB", "size_mb"), ("Journal", "journal"),
                 ("Sync", "sync"), ("Busy ms", "timeout")], s_rows)
        if s_rows else p.text("No SQLite shards present yet.")
    ], title="SQLite Shard Durability"))

    h_rows = [{
        "name": str(h.get("name") or ""),
        "binary": str(h.get("binary") or ""),
        "status": "installed" if h.get("installed") else ("dormant" if h.get("dormant") else "missing"),
        "version": short(str(h.get("version") or ""), 40),
        "mem_iso": "yes" if h.get("memory_isolated", True) else "NO (shared!)",
    } for h in (data.get("harnesses") or [])]
    kids.append(p.card([
        p.table([("Harness", "name"), ("Binary", "binary"), ("Status", "status"),
                 ("Version", "version"), ("Mem Isolated", "mem_iso")], h_rows)
        if h_rows else p.text("No harness adapters found.")
    ], title="Installed Harness Matrix"))

    return p.render(kids), p.actions, data


EXEC_BUILDERS = {
    "board": build_board,
    "objectives": build_objectives,
    "permits": build_permits,
    "leverage": build_leverage,
    "topology": build_topology,
}


def dispatch_exec_action(home: Path, argv: list[str], *, confirm: bool = False,
                         note: str = "") -> tuple[int, dict]:
    """Handle Phase 7 executive actions without subprocess spawn overhead."""
    from holon.ux import act as _ux_act

    if len(argv) < 2:
        return 400, {"error": "invalid executive action argv"}
    pair = f"{argv[0]} {argv[1]}"
    try:
        if pair == "board pack":
            return 200, {"applied": True, "result": _ux_act.board_pack_generate(home)}
        if pair == "janitor scan":
            return 200, {"applied": True, "result": _ux_act.janitor_scan(home)}
        if pair == "board decide":
            if len(argv) < 4:
                return 400, {"error": "board decide requires <pack:item> <decision>"}
            target, decision = argv[2], argv[3]
            if ":" not in target:
                return 400, {"error": "target must be '<pack_id>:<item_id>'"}
            pack_id, item_id = target.split(":", 1)
            dec = decision.lower()
            if dec == "reject" and not confirm:
                return 409, {"error": "confirm required to reject board decision", "argv": argv}
            return 200, {
                "applied": True,
                "result": _ux_act.board_decide(home, pack_id, item_id, dec, note=note),
            }
        if pair == "permit revoke":
            if not confirm:
                return 409, {"error": "confirm required to revoke external-action clause", "argv": argv}
            if len(argv) < 3:
                return 400, {"error": "permit revoke requires <repo>:<clause_id>"}
            target = argv[2]
            if ":" in target:
                slug, cid = target.split(":", 1)
            elif len(argv) >= 4:
                slug, cid = target, argv[3]
            else:
                return 400, {"error": "permit revoke requires <repo>:<clause_id>"}
            return 200, {
                "applied": True,
                "result": _ux_act.permit_revoke(home, slug, cid, reason=note or "revoked via web console"),
            }
    except Exception as exc:
        return 400, {"error": str(exc)}
    return 404, {"error": f"unknown executive action: {pair}"}


__all__ = [
    "EXEC_BUILDERS",
    "EXEC_PAGE_NAMES",
    "build_board",
    "build_leverage",
    "build_objectives",
    "build_permits",
    "build_topology",
    "dispatch_exec_action",
]
