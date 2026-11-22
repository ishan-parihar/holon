# Chair rulings, 2026-11-22

| # | ruling | consequence |
|---|---|---|
| 1 | **Anchor ₹1.5 LPM, 5 days a week** | ₹150,000/mo = ₹1,800,000/yr = **₹18.0 LPA** anchor. With the ₹80k/mo floor (**₹9.6 LPA**) the Noida band is 9.6→18 LPA, a 1.88x ratio against the international 1.40x. Same shape, different currency. |
| 2 | **One page résumé for everything** | **Deletes the corpus fork.** No `resumes-noida/`, no `RESUME_PAGE_LIMIT=2`, no re-derivation of `page_density.py`'s one-page geometry, no second renderer. |
| 3 | **Reuse the résumé for Noida — "why can't we?"** | **We can, with no blocker.** Measured: contact block already carries an Indian city and an Indian country code; **0/11** variants mention visa, sponsorship or relocation; the only `US` string is *"remote IST, 5-6h US/EU overlap"*, a timezone preference, not a work-authorisation claim. |

## Ruling 3 in full, because it removes work rather than adding it

The 11 variants are keyed by **role family**, and the families are market-neutral (AI infra, platform,
MCP protocol, MCP contract, founding, distributed systems, backend, plus 3 orphans). An Indian
employer reads the same evidence: shipped systems, LOC, test markers, MCP tools.

So the Noida lane needs **no new résumé artefact at all**. It needs:

- the same 11 `.md` files
- the same one-page renderer and the same `ONE_PAGE_LIMIT = 1`
- the same three corpus gates (`resume-figure-truth`, `resume-page-density`, `resume-corpus-agreement`)
- **one thing only**: a lane-appropriate **cover letter / note**, because that is where market
  register differs and where the ₹ anchor is negotiated — never on the CV.

The one arguable edit is *"remote IST, 5-6h US/EU overlap"*, which reads oddly for an onsite Noida
role. It is a preference line, not a constraint, and it is not wrong — but if the Chair wants a Noida
variant of that single line, that is a one-line template change, not a corpus fork.
