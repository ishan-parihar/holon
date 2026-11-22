# VERIFICATION — every finding checked before adoption

Standard applied: open the cited file and line, and give each finding one of four verdicts. The
reviewer's own labels are **not** adopted on trust — three claims in a prior round were wrong.

| # | class | reviewer said | I checked | verdict |
|---|---|---|---|---|---|
| F1 | BOTTLENECK | my "constants-only" claim is REFUTED | `fit.py:1352-1354` reads `spec.get("package_floor")` → `pkg.get("first_offer_floor_usd")`; 1412-1418 reads `positive_signals` | **UPHELD** — I was wrong; claim too strong |
| F2 | BOTTLENECK | 20/36 stalls are ref-staleness, not captcha | 15 CLICKED_NO_XHR + 5 AX_CLICK_FAILED vs 2 captcha, from my own MEASURED.md | **UPHELD** — arithmetic checks |
| F3 | REDUNDANCY | Stack A/B violation + miscount | `holon/capabilities/decisions.py` = 16,463 B in kernel, **absent** from `$HOLON_HOME`; `grep -l decide.py` → **3** files (`inbound_recon.py`, `apply.py`, `judgement.py`) | **UPHELD** — my plan was wrong twice |
| F4 | REDUNDANCY | keeping `target_markets:` preserves a dead block | the block has 0 readers; plan 13 §1 said "keep as-is" | **UPHELD** |
| F5 | REDUNDANCY | duplicate density reporters not in evidence | the pack never quoted those function bodies | **UPHELD** as a pack gap, not a system finding |
| F6 | FRAGMENTATION | floor fragmentation, partly refuted | 1354 reads the spec first (60000 is an `or` fallback) — the literal is a *fallback*, not the rule | **UPHELD in part** |
| F7 | FRAGMENTATION | plan 13 omits the ₹1.5 LPM anchor | plan 13 had only `monthly_floor: 80000` / `annual_floor: 960000`; still asked the Chair for the anchor | **UPHELD** — my plan predated the ruling. **Fixed** |
| F8 | FRAGMENTATION | 37 vs 54 non-receipts conflict | 21+7+3+6 = 37; 141−87 = 54. Both appear in my pack | **UPHELD** — my own arithmetic conflict |
| F9 | FRAGMENTATION | "two résumé ledgers" not in evidence | ASK.md named it with no path or line | **UPHELD** as a pack gap |
| F10 | INTEGRATION GAP | no Noida consumer in notes/field sheets | plan 12's field sheet hardcodes `140000 USD` / `100000 USD`; plan 13's order stops at recon | **UPHELD** — new to me |
| F11 | INTEGRATION GAP | dead lanes + stale CANDIDATE_FACTS | `judgement.py:75` names `clef-flash`/`span-01-lite`; 47 cached rows from `clef-flash` | **UPHELD** — already measured independently |
| F12 | INTEGRATION GAP | `probe_confirmation` accepts any 2xx | same source as my own MEASURED.md finding | **UPHELD** — already measured independently |
| F13 | INTEGRATION GAP | `remote_ok`, `exemption_for`, `I-TRACTION.md` not in evidence | ASK.md listed them without quoting them | **UPHELD** as a pack gap |

## Summary

**13 findings: 13 upheld** (10 as stated, 3 as pack gaps rather than system findings). **Zero
refuted.**

Four of my own claims were wrong and are corrected in `OUTLINE-PLAN-13.md`:
1. "all geography and comp policy is constants" → the floor **is** a spec read
2. "reuse the kernel's decisions client" → **law 10 forbids it**; build a Stack B client
3. "adding another would make three" → there are already **three**
4. "keep `target_markets:` beside `markets:`" → **replace it**

Plus one arithmetic conflict inside my own pack (37 vs 54 non-receipts) that must be recomputed from
the ledger before either figure is reused.

## The three that most limit the objective

1. **F1** — lane-blind scoring, $-only money parsing, post-floor stale classification. The
   top-of-funnel gate for both lanes.
2. **F2 + F12** — form stalls, label-less fills, false-positive receipts. Fixing recon only pushes
   more roles into an apply layer that loses them.
3. **F10 + F7** — no Noida consumer, and the ₹1.5 LPM anchor missing. Under one shared CV, the
   *note* carries the whole Noida differentiation.
