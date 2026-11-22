# LAW — the rules a proposal must survive, verbatim

These are the operator's standing constraints. A proposal that breaks one is not a
proposal.

1. **Acquisition only.** The department's objective is to acquire a job. Nothing in
   it may take an outbound action on the operator's behalf without an explicit,
   per-action approval.

2. **No outbound sends.** No email, message or application is sent without
   `--approval <token> --reason "<why>"`, checked by `outbound_gate.py
   --assert-closed` before any send.

3. **No salary-floor change without the Chair.** The standing anchors are:
   `salary_min_usd: 140000`, `first_offer_acceptance_floor_usd: 100000`,
   `salary_target_usd: 180000`, `anchor_depends_on_company: true`,
   `equity_min_pct: 0.25`, `equity_target_pct: 1.0`
   (`capabilities/identity/candidate-profile.yaml`). The $100k figure is a floor, not
   a target, and the anchor depends on the company.

4. **No re-arming `talent-*` lanes.**

5. **Outreach protocol (the operator's own words):** "Each outreach requires a
   separate research agent deployment and the outreach message synthesis only happens
   after ensuring that the outreach messages are grounded in that context."
   Enforced by `grounding.py check` → `lint_proposal.py`.

6. **One writer per database** (kernel law L3). Other capabilities open another's
   database read-only.

7. **Enumerations come from `vocab.py`** (L5). **Migrations are new files** (L6).

8. **A defect found by a real run gets a guard test and a ledger row in the same
   commit** (AGENTS.md). The ledger is `docs/REGRESSION.md`, checked by `holon lint`.

9. **Tests first** for any change to the graph, the contract, security or drivers
   (L9).

10. **Instance specifics stay out of the universal repo.** Hosts, paths, chat ids and
    keys live in `$HOLON_HOME`.

11. **Two stacks, never one.** Stack A is this kernel and overlay. Stack B is the
    operator's production venture runtime. A finding about one is never evidence
    about the other.
