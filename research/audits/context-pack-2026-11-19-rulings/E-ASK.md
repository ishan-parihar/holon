# E-ASK — the rulings this round is asked to advise on

Sixteen rulings, R1–R16 (R10–R12 are one row with three decisions).

Every row below waits on the operator (the Chair). None is agent work: the plan's own discipline says
a Chair-gated row is not a row an agent may implement to make a gate go green. The facts here are the
repo's; what this round is asked for is a **recommendation with its reasoning** for each — including
"the pack does not settle this" where that is the honest answer.

The facts in each row are re-measured at HEAD unless a row says otherwise.

| id | question, stated as the subject's own facts | what it unblocks | what leaving it costs (measured) |
|---|---|---|---|
| **R1 · D1** | Where does the Agape→Eros edge land? The design's findings F1–F8 (# SECTION D-ANALYSIS) establish the coupling object does not exist and there are zero coupling edges; `repair` is the stage a recurring *integrity* finding opens today (Agape), and `variation` is the stage a *candidate improvement* enters (Eros). One mechanism currently sits on one side and its name is drawn from the other. | W2.1, W2.2 — the edge's routing | the mechanism keeps its name while its verb disagrees; the self-healing drive cannot hand work to the self-evolving one at all |
| **R2 · D2** | What is the arbiter's rule? `holon/integrity/balance.py` computes four readings (measured: 581 lines) and gates nothing; its only caller prints. The plasticity cap is withdrawn and unreplaced. The two drives share six ceilings in `service.py` (`[budget] max_running_per_dept` = 0, `max_runs_per_dept_per_day` = 0, `max_body_firings_per_day` = 4, `[lanes]` defaults). | W2.2, W2.3 — Branch E's arming | the trade stays implicit in a config off-switch and shared budget contention |
| **R3 · B7** | Ratify AD-007 superseding AD-006? AD-006 (four axes + three-process thesis) carries no binding/falsifier while AD-001..AD-005 do; `holon lint --strict` exits 1 on `ad.bound` for it and it is the **one error** in the gate (LIVE, pristine archive). Every repair path is closed: `genome rec amend` is refused (`records.mode is immutable`), `rec supersede --by AD-007` is refused because AD-007 does not exist, `genome ad` mints with `Status: Active` — so minting is ratification. | the gate reaching zero | every future "the gate is green" claim is false while a true finding stands |
| **R4 · D6** | What does `--strict` mean? AGENTS.md says "zero errors and zero warnings"; the measured pristine archive is **1 error / 105 warnings**, and 93 of the 105 are warnings about content AGENTS.md itself assigns to the operator's overlay (dated records, the operator's own tooling paths, asks left open). The universal repo is forbidden to rewrite that history ("never edited past its status line"). | W5.6, and whether CI enforcement means anything | the gate's meaning stays ambiguous: a contributor cannot tell a blocking finding from a backlog one |
| **R5 · D3** | Do `record.*` findings fail `--strict` on an overlay? 58 of the 64 `record.status` warnings are records with no frontmatter at all, most predating the tool that declares the vocabulary; six more carry an off-vocabulary status. | the manifest's bite on the operator's own tree | a false red on the operator's content, which is the gate nobody reads |
| **R6 · D4** | Do census and redundancy belong on the heartbeat? Census is a 1.33 s walk (PRIOR, recorded in the plan) and is deliberately off; redundancy has no scheduled reader at all. | periodic detection of orphaned and unconsumed classes | orphaned classes are only found when someone remembers to look |
| **R7 · D5 / R3** | Must a migration require an explicit step rather than riding on DB open? On 2026-11-18 a peer committed migration `0032` before the vocabulary it needed; the live instance refused every kernel call for hours because the CHECK accepted a word `vocab.py` did not know. Any writable kernel over a live home can still upgrade production. | the outage class, permanently | the outage repeats with the next uncoordinated commit |
| **R8 · B8** | Does the kernel's `--supervisor` keep a shell? It does today: `shell=True` in the supervisor conformance. The dashboard-side fix closed the trap the same class had on the other side. | a remote-command path the Chair owns | a supervisor command path that can run an arbitrary shell |
| **R9 · B9** | Is `holon.toml` governance the instance's or the kernel's? Both sides keep reading the same file; ownership has never been stated. | the config contract | every config question re-litigates the same boundary |
| **R10–R12 · H27** | What is `holon onboard`'s genesis? One kernel command whose every step derives from live state is specified and waiting; the three named decisions are its genesis. | cold start being one command | a fresh organization is assembled by hand every time |
| **R13 · H11 residue** | Bind an employee to jcode. The kernel half is fixed and guarded (the run-token claim was re-proved false; `test_the_run_token_reaches_a_stdio_mcp_server` and `test_an_unknown_run_token_is_refused_rather_than_falling_back` carry it); what remains is that no employee is bound to the seam. | the jcode seam being exercised by work | the seam's conformance is measured once and never again |
| **R14 · H22** | The browser charter contradicts its own manifest. `$HOLON_HOME/bylaws/units/browser.toml` is instance law (`category = "surface"`, `tier = "core"`); the register says the ruling was deliberately not made by a maintainer. | the charter matching the manifest it declares | a unit whose charter and manifest disagree |
| **R15** | What happens to the 93 overlay-content warnings? Move the dated records to the overlay wholesale, keep them as warnings on the universal repo, or amend the scrub's scope to exclude `docs/design/` from the strict gate. | the warning count meaning something | 93 warnings nobody can clear are 93 warnings nobody reads |
| **R16 · A3** | Does the dream engine run? `holon dream` proposes rows nobody has read (its report has no reader; the six-tab surface is deferred by design); the engine defaults `enabled = false`, `auto_commit = false`. | the engine either being used or being closed | a pass that runs and is never read is the unattended write the module exists to avoid |

## How to answer

For each row: a **recommendation** (one of the pack's named options, or a named alternative), the
**reasoning** (which facts carry it), the **reasoning gap** (what the pack does not settle, and what
measurement would), and how **confident** the pack lets you be. A row whose answer is "not in
evidence — here is the measurement that would settle it" is a complete answer and better than a
confident guess.