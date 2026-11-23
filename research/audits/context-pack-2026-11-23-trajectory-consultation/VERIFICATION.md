# VERIFICATION — what to do with the reply before adopting anything

A reviewer's finding is a **hypothesis about your artefacts**, never a verdict. Work this list in
order when `RESPONSE.md` appears. Do not skip step 0.

---

## 0 · Prove the reply audits THIS subject, before reading a single finding

Count the subject's own distinctive terms and the reviewer's against **both** the pack as sent and
the reply. Near-zero subject hits with substantial reviewer hits on both sides means the reply is
about your system. A wrong-subject reply reads as a rejection of your trajectory, and every finding
in it comes back "not in evidence" — indistinguishable from a real gap.

Subject terms to count: `Ishan` · `holon` · `Noida` · `operant` · `MCP Gateway` · `IN-001` ·
`agentic-OS` · `Design Aesthetics` · `10k Cashflow` · `eros` · `agape` · `Telos` / `TL-0001`

Plausible wrong subjects, named in advance: a generic career-coaching reply; a codebase audit of
the kernel; a reply about the LinkedIn profile round (a sibling subject); a reply about the
job-outreach pipeline.

**If the reply is about something not named above — say so and stop.**

---

## 1 · For each of the eight rulings

1. **Does the cited key exist?** Open the artefact and the key. A recommendation resting on a key
   that does not exist is void.
2. **Is the population the one the claim assumes?** The two lanes are not interchangeable
   (`# SECTION C-LAW` L2). A reply that averages USD and INR lanes is wrong regardless of its
   conclusion.
3. **Is the basis the one the claim assumes?** Earned vs submitted (113 vs 141), liquid vs net
   worth, repository gates vs client outcomes.
4. **Recompute the arithmetic.** Published rescaling claims have failed this step and been voided.
5. **Separate three verdicts and never merge the first two:**
   - **their finding, verified** — the pack was wrong, the reviewer is right
   - **my finding, prompted by theirs** — the reviewer's framing exposed something the pack could
     not see, but their specific claim is wrong
   - **unknown / not in evidence** — say so, and name the measurement that would settle it

## 2 · The specific traps this pack sets

| trap | where | what to check |
|---|---|---|
| a stale figure presented as present | `# SECTION D-EVIDENCE` E1 | the runway review is **2026-07-13**, 133 days before this round. Any present-tense claim about liquid capital is unsupported |
| the logbook read as a lived record | E4 | **7,982 of 7,984** entries were written on one day (2026-10-22). A trajectory claim drawn from it is reading a reconstruction |
| `submitted` read as earned | E2 | 141 submitted, **28 unearned**, **113 earned**. Last earned 2026-10-14 — **40 days ago** |
| a per-repo aggregate read as public | E6 | `mcp_tools_total` is over 21 of 76 repos, not the 48 public ones |
| the telos read as ratified | B-STATE | TL-0001 is `stated`, not `current` |
| the drives read as wired | E5 / B-STATE | 0 of 5 initiatives carry a drive attribution |
| the pathway read as adopted | F-STRATEGY | `GOALS.md` is explicitly **not yet ruled**; the KB's one decision item is held at **65% confidence** |
| Offer 3's price read as set | G-OFFERINGS | the band is `$______` — **blank and not an agent's to invent** |

## 3 · Then act, in the same session

- amend the owner record (the profile, the genome entity, or `TODO.md`) — never a second table
- file any decision needing a human as a **new question** on the owner record (`genome q add`)
- put the change in the plan's resume-here section
- record the verified findings here, with the anchor that carries each

## 4 · What to keep from this round

| artefact | fate |
|---|---|
| `pack.spec` + `PACK-AS-SENT.md` | build input and its one output; the next round edits the spec, never the blob |
| `measure.sh` | the measurement behind every figure — re-derive, never trust |
| `REVIEWER-PROMPT.md` | sharpen for the next round |
| `RESPONSE.md` | the reply verbatim |
| verified findings | the owner record — the only durable output |
| retracted claims | the record, named as retracted; a deleted wrong number gets re-derived |

---

## Note on the live tree

`candidate-profile.yaml` is edited by the operator's own automation while rounds run. It changed
90 seconds after this pack was first built (2026-11-23 06:00:38 → 06:02:16), which the drift gate
caught. **Before pasting, re-read the pack's first lines and grep it for two subject markers** —
the leading subject line and one figure from D-EVIDENCE — in case the tree moved again.