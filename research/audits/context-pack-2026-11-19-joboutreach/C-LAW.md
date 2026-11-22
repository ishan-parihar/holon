# C-LAW — the rules a proposal must survive, verbatim

1. **Acquisition only.** Nothing takes an outbound action without an explicit,
   per-action approval.
2. **No outbound sends** without `--approval <token> --reason "<why>"`, checked by
   `outreach_gate.py --assert-closed` before any send.
3. **No salary-floor change without the Chair.** `salary_min_usd: 140000`,
   `first_offer_acceptance_floor_usd: 100000`, `salary_target_usd: 180000`,
   `equity_min_pct: 0.25`, `equity_target_pct: 1.0`
   (`capabilities/identity/candidate-profile.yaml`). The $100k figure is a floor, not a
   target.
4. **No re-arming `talent-*` lanes.**
5. **Outreach protocol (the operator's own words):** "Each outreach requires a separate
   research agent deployment and the outreach message synthesis only happens after
   ensuring that the outreach messages are grounded in that context."
6. **One writer per database** (kernel law L3).
7. **Enumerations come from `vocab.py`** (L5). **Migrations are new files** (L6).
8. **A defect found by a real run gets a guard test and a ledger row in the same
   commit.**
9. **Instance specifics stay out of the universal repo.**
10. **Two stacks, never one.** A finding about one is never evidence about the other.
