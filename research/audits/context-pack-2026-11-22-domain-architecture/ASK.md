# ASK — what this round asks

## The operator's words, verbatim

> *"Utilize /context-pack-review to utlilize the hydrogen model for auditing/reviewing the existing
> domain-specific-architecture so that we can find its bottleneck, redundancies, fragmentations, and
> integration gaps for upgrading it, so that it addresses the optimal objective acheivement for the
> career-pipeline effectively."*

## The objective it must achieve

**Land a high-paying job.** International: remote-first, floor $100k, anchor $140k+equity. Noida
(2026-11-22): onsite/hybrid/remote, floor ₹80k/month, anchor ₹1.5 LPM.

Both lanes in one infrastructure with a separate tag.

## What is already settled — do not re-litigate

1. **The three résumé gates are wired and green.** 82 ok / 2 warn / 0 fail on career-pipeline smoke.
2. **The renderer promotes on success.** A failing render writes `<name>.overflow.pdf` and never
   touches the canonical path. Mutation-verified, 5 tests.
3. **The measurement engine is re-runnable** and its output is what the figure-truth gate reads.
4. **`needs-human` routing is correct** for captcha, egress and selector failures. The captcha guard
   deliberately never solves and never bypasses.
5. **One-page résumé, reused across both lanes.** Chair, 2026-11-22.
6. **Rulings 1-3 in `RULINGS.md`.**

## The four things to find

**1. THE BOTTLENECK.** One place that bounds everything above it. A candidate answer: the scorer
consumes two profile fields and hardcodes the geography and comp policy, so no spec file can change
behaviour. Verify or refute, and if there is a worse one, name it.

**2. REDUNDANCIES.** Things that exist twice where one would do. Known instances to check for more
like them: two live density reporters with incompatible schemas (`lint_resumes.py:1161-1210` vs
`page_density.py:441-492`); duplicate venv re-exec; duplicate gate callers with different env
handling; three `decide.py` shell-outs where `holon/capabilities/decisions.py` already exists.
And three **decoys** already found — files that look authoritative and are wired to nothing:
`capabilities/lead-scan/fit-spec.yaml`, the `capabilities/identity/professional/` tree (removed), and
`capabilities/identity/sub-systems/professional/smoke.yaml` (read only by `venture import` as a
template).

**3. FRAGMENTATIONS.** One concept split across N homes. Candidates: the three copies of the salary
floor (`fit-spec.yaml` → `fit.py` literals → `lead-scan/reddit_lead_scan.py:129 FLOOR_YEAR_USD`);
the two résumé ledgers; the field inventory carried as refs in one place and labels in another.

**4. INTEGRATION GAPS.** A producer with no consumer, or a consumer that reads the wrong thing.
Candidates: `relocation_ok`/`sponsorship_ok`/`remote_ok` declared with zero readers; the India
exclusion that cites `target_markets` but reads a constant; `exemption_for` (in the outbound gate)
with no caller outside its own definition; `I-TRACTION.md` generated and read by nothing.

## How to answer

Treat the pack's claims as **CLAIMS TO AUDIT**, not as ground truth. For each finding state:
**Verified** (open the cited file and line), **your finding prompted by mine**, or **not in
evidence**. If a claim here is wrong, say so — three claims in the last round were.

Name file and function for every finding. A finding without a line number is an impression.
