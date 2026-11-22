# Re-ranked opportunities — 2026-11-17

Scored with the aroute decision model (`decision-pool` → `jev-latest`), question type `score`,
scale 0 = strong match, 1 = partial, 2 = weak. **Lower is better.**

| role | score | conf | salary | visa |
|---|---|---|---|---|
| Specific Labs — Founding Engineer | **0.69** | 0.53 | $120–200K + 0.3–1.5% | Will Sponsor |
| Ello — AI/ML Engineer | 0.67 | 0.50 | $166–230K | Will Sponsor |
| MTS Research Engineer (NY) | 0.67 | 0.50 | $125–300K | Will Sponsor |
| Cekura — Member of Technical Staff | 0.71 | 0.56 | $150–200K + 0.2–0.8% | Will Sponsor |
| Tenor — Founding Engineer, Agent/Data | 0.73 | 0.60 | $150–200K + 0.5–1.5% | Will Sponsor |
| Limrun — Founding Engineer (Istanbul) | 0.73 | 0.58 | $75–180K | no visa needed |
| Senior SWE AI (NY) | 0.76 | 0.64 | $180–250K | Will Sponsor |
| Limrun — Founding Engineer (SF) | 0.79 | 0.68 | $180–300K | Will Sponsor |

## Read this carefully before trusting the order

**The scores are weakly discriminating.** They span 0.67 to 0.79 on a 0-to-2 scale, and every
confidence is between 0.50 and 0.68. The model is saying "these are all roughly partial matches"
with slight leanings. Do not treat a 0.67 as meaningfully better than a 0.73.

**The ranking measures match, not reachability.** Limrun SF scores *worst* (0.79) despite paying
the most and offering sponsorship, because the rubric penalises the Go and Kubernetes gap. That is
the model being accurate about skills and silent about the fact that Limrun will actually read a
Rust systems engineer. A low score here is not a reason to skip the highest-paying option.

**Two entries I have not verified.** Ello (0.67) and the anonymous "MTS Research Engineer" (0.67)
came from the YC list, not from research. Their scores are as reliable as the description I fed
the model, which was one line each.

## What this is for

Use it to order the *outreach* queue when time is short, not to decide who to skip. The three
with proposals written (Tenor, Limrun SF, Limrun Istanbul) score 0.73, 0.79, 0.73, all mid-pack,
and are the right first three because the addressability is confirmed and the drafts exist.

Re-run with `scripts/decide.py --via aroute --model decision-pool --question score` and a longer
per-role description (paste the actual posting text, not a summary) for a sharper result.
