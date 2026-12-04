---
status: executed
date: 2026-11-18
---

# Foundational finalization gaps — LifeOS · goal-pipeline · stage-diagnostics

**2026-11-18. Red-team of the surface area. No changes made.**

The question this answers: *what is still unfinalized, in each of the three systems, and what
would break if we started building on it tomorrow?*

---

## The headline

**Nothing in the three systems is blocked on anything technical. Every remaining gap is a
decision, not a task.** The Notion API is live, the stage science is written, the model is
canonical, the code is green. What is missing is *ratification* — and the gaps have been
accumulating behind a single unmade decision for several turns.

That is the risk: the longer the decisions wait, the more work is downstream of them.

---

## 1 · LifeOS (the Notion side)

### What is done

| item | state |
|---|---|
| Notion API | **live** — `200` authenticated as `LifeOS`, 100+ databases visible |
| Drives database | **4 rows**: Agape · Eros · Communion · Agency |
| Quadrants database | **4 rows**: UL · UR · LL · LR |
| Logbook | 7,984 rows · Streams 41 · Trajectory 1,071 |
| Stage Cells / Stage Lines / Axes | present, **two databases each** |

### Gaps

| # | gap | breaks if we build |
|---|---|---|
| L1 | **The line collision is undecided.** `Lines of Development` holds **51 rows** from the old corpus (Somatic, Cognitive, Spiritual, Morals, Willpower, Economic Systems, Cultural Development…). The canon has **15**. Verified live today: still 51. | every reading downstream must choose between two line sets; Phase 6 would write the collision into the schema |
| L2 | **No schema applied.** The six properties (Axis multi-select, Genre, Genre Scope, Practice Form, Lesson Domain, Drive) exist only in the design record. | nothing; this is the safe gap |
| L3 | **942 views never enumerated.** The blocker was the API; the API is live and the views still haven't been listed. | the existing views are the operator's; a schema change without knowing them risks breaking dashboards silently |
| L4 | **2,738 unclassified rows** may hold practice/lesson material that changes §4's genre counts. Unverified. | genre counts could be wrong by an unknown margin |
| L5 | **The `UNINSTRUMENTED` set is wrong or right, unadjudicated.** `rest` is in it; the A2 author argues `rest` is not a line at all but a case of `conation` (8 cells of support). | `read_line` returns `unreadable` for a line that may not exist |
| L6 | **The telos row is `stated`, not confirmed.** 0 confirmed rows in the whole pipeline. | the pipeline has no ratified root |
| L7 | **`notion_client.py` still honours the dead proxy.** `urllib.request.urlopen` reads `HTTPS_PROXY` (127.0.0.1:43117, port CLOSED). Every Notion call from the client fails. **The fix I proposed in `2026-11-18-blockers-and-plan.md` was never applied.** | any tool run outside my manual `curl --noproxy` will fail exactly as it did for six hours |

---

## 2 · goal-pipeline (the genome)

### What is done

| item | state |
|---|---|
| Telos | 1 row, `[stated]`, three processes named in its own words |
| Axes | **8 rows, of which 4 `current` and 4 `superseded` tombstones** |
| Eros | 4 rows (Wealth · Power · Impact · Understanding) — the *objects*, not the drive cells |
| Vectors | 4 (Capital · Reach · Time · Leverage) |
| Initiatives | 6 (IN-001..004 `chartered`, IN-005 `proposed`, IN-006 `retired`) |

### Gaps

| # | gap | breaks if we build |
|---|---|---|
| G1 | **No `drive` kind.** The telos covers eros; agape/agency/communion have no row. The telos agent's design (a new `drive` kind, coordinates on work) is written and uncommitted. | the motivational field is unrecorded; the telos is half-covered |
| G2 | **D2 — initiatives compound superseded axes.** Verified today: `IN-001 → AX-004`, which is `[superseded]`. `genome lint` reports **0 errors** because `initiative.compounds` carries no `taint`. | four of five live initiatives point at dead axes, silently |
| G3 | **`required_in: ["committed"]` on drives would block IN-001..005.** Five operator attributions before anything can be committed. The agent flagged this as the load-bearing cost. | adopting the drive kind *without* the attributions freezes the pipeline; adopting `required_in` without the kind is impossible |
| G4 | **No axis readings.** `axis` has no `current`/`as_of`; `capacity`/`rate_metric`/`rate_target` empty on all eight. All four vectors `standing=unknown`. | **conflict detection is impossible** — "substrate failing while ambition rises" cannot be reported because there are no readings to compare |
| G5 | **A5's slope has no implementation.** Specified, never built. | the vertical is prose |
| G6 | **`genome lint --only core` does not run kind checks** (`run_lint` only calls `lint_kinds` when `only is None`). A migration gated on `--only core` passes vacuously. | a green gate that tested nothing |

---

## 3 · stage-diagnostics

### What is done

| item | state |
|---|---|
| Model as code | `lens_model.py` — 15 lines, 4 axes, A5 refused, 5 pure-function rules |
| Read path | serves the canonical table; the dead axis table is **deleted** |
| Doctor | reports **model/corpus agreement**, including the `meaning` false friend |
| Drive layer | `drive_of` / `prescription_for` / `f3_evidence`, `lens drives` CLI |
| Tests | **126 passing**, mutations caught |
| Stage science | **255 cells authored** (15 × 17), 0 crosswalk mismatches |

### Gaps

| # | gap | breaks if we build |
|---|---|---|
| S1 | **14 of 15 lines have zero corpus cells.** `lens read` returns `unreadable` for essentially everything. | the tool is correct but nearly empty; the cells exist as markdown, not as Notion rows |
| S2 | **No parser.** The evidence-class taxonomy (measured/mixed/narrated) is a design document. | nothing reads rows into evidence |
| S3 | **F3 is `unanswerable`.** 0 comparable pairs; 49% of journal entries unread. | the drive layer is unreadable and uncalibrated |
| S4 | **The relay-antecedent field is rung-gated but unbuilt.** Below rung 11 a holon cannot supply an antecedent; the schema assumes it. | relapse rows from below rung 11 will look like missing data but be missing *capacity* |
| S5 | **`depth_status` cannot express why a cell is partial** (F22). Four distinct failure modes collapse into one token. | a reader cannot tell a build task from a cut from a limit-concept |
| S6 | **Per-line terminal rungs are not in the model.** §8.4.1 says dyadic lines stop at 13, activity/flow lines reach 17. The code assumes a flat 17. | the matrix would be authored and read as 15×17 when the evidence supports a ragged shape |

---

## 4 · What I would fix first, in order

The ordering principle: **unblock the most downstream work per unit of decision.**

| # | fix | why here |
|---|---|---|
| **1** | **The proxy** (`notion_client.py`) | it is the only *technical* gap, it is small, and until it is fixed every Notion-adjacent check fails for the next person. Nothing else can be verified without it. |
| **2** | **The line collision** (L1) | it gates Phase 6 entirely. Replacing 51 rows, joining them, or mapping them are three different schemas. |
| **3** | **Per-line terminal rungs** (S6) | the stage science is 255 cells; if the matrix is ragged the model must say so *before* the cells become Notion rows. |
| **4** | **The proxy → the 942 views** (L3) | cheap once 1 is done, and it de-risks every schema change |
| **5** | **The drive kind + the attributions** (G1/G3) | the telos is half-covered and five initiatives are blocked on five operator choices |
| **6** | **The taint fix** (G2) | one line of config, and it makes four dead links visible instead of silent |
| **7** | **`depth_status` reason codes** (S5) | the 255 cells are written; retrofitting a field is cheaper than rewriting the vocabulary later |

---

## 5 · What is NOT a gap (deliberately)

- **The four-genre model.** Superseded by the evidence-class taxonomy; do not re-adopt.
- **The old five axes in the corpus.** They are evidence, not ontology. The corpus cannot
  bootstrap the lines — measured.
- **A sixteenth line for the body-as-constraint.** The A1 author's F1 instance is real, but the
  fix is probably declaring `vitality`'s evidence *relational* at rungs 11+, not adding a line.
- **The KosmOS corpus's `meaning`.** A false friend — different axis, different construct.

---

## 6 · The one structural risk

**All three systems have an unratified canonical model and a large body of work downstream of
it.** The canon (`2026-11-18-the-canonical-lifeos-model.md`) says it is authoritative and that
where another document disagrees, it wins — but it has **no AD record**. AD-006 covers the four
axes and the three-process thesis; it does not cover the fifteen lines, the four drives, the four
genres, or the A5 vertical.

So the model that 255 cells, three design documents and a code module all depend on is **canonical
by assertion, not by decision record.** Every downstream artefact inherits that.

**The cheapest fix is an AD.** Ratify the model as AD-007, list what it supersedes, and the
"canonical by assertion" problem ends. That is one document, and it is upstream of every other
gap in this file.

---

## 7 · What I did not check

- **I read only a handful of the 255 stage-science cells in full.** The rest I trust to the
  crosswalk validator and the authors' self-reports. A cell-level audit is a separate job.
- **I did not read the 973-line design review's other 30 findings.** Two are verified and recorded
  (the stack's required-genre contract, and the fabricated `stage: 0`). The rest are unexamined.
- **The 375-row gap is unexplained** (7,984 − 2,738 ≠ 4,871). Nobody has traced it.
- **The holon kernel test suite was not run** (858s). Four commits landed from another session
  since my last run; I cannot say whether they are green.
- **Notion writes: none attempted.** Everything is design.
- **The `Lines of Development` properties** were read from one row only, so I cannot say whether
  they carry stage readings.