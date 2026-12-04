# 2026-11-16 — the draft-quality regression, dated

Status: **found and quantified.** Corrects an over-generalisation made on 2026-11-16
round 4 ("the corpus is mostly mail-merge"), which was measured on the 22-item ready
subset and does not hold for the corpus.

## What changed

`departments/career-pipeline/scripts/enrich_drafts.py` was rewritten to be
**deterministic and model-free**. Its own docstring says so:

> `draft_hooks` — DETERMINISTICALLY and MODEL-FREE. No LLM is called

and `render_draft`:

> Model-free and deterministic: the same hooks render the same text every time, which
> is what makes the idempotency check (R4) meaningful — if this called a model, "did
> the row change?" would be unanswerable.

The hooks come from `opportunity-recon/core/outreach.py:_hooks()`, which for a job role
produces exactly:

```python
subject      = f"{lead} for the {title}"          # lead = a keyword, e.g. "mcp"
opener       = f"Hi, {company}'s {title} caught my eye. "
proof_line   = f"Most relevant proof: {proofs}"   # the candidate's own repos
call_to_action = "Would a short conversation be useful?"
```

There is **no slot for anything specific about the company.** `_pick_proof()` chooses the
*candidate's* projects by keyword match. So a deterministic job draft is mail-merge by
construction, and no improvement to brief data can change that.

## The measurement

225 job items carry a non-empty `outreach_draft`. Classified:

| class | count | median words | created (month) |
|---|---|---|---|
| internal status note | 1 | — | Sep: 1 |
| **template mail-merge** (`"caught my eye"` / `"Most relevant proof:"`) | **53** | **34** | **Oct: 31 · Nov: 22** |
| **company-specific** | **171** | **147** | Aug: 2 · Sep: 65 · Oct: 101 · **Nov: 1** |

Read the created-month row for `rich`: 168 of 171 predate November. Read it for
`template`: **all 53 are October or November.**

That is the regression, dated: the switch to deterministic rendering landed around the
end of October 2026. Before it, drafts were written per-company. After it, new items get
the template.

## What the good ones look like

A company-specific draft from the corpus (Persevio, 214 words):

> Hi Persevio team,
>
> Building Viona — an AI recruiter that holds deep voice conversations to understand
> nuance, context, and potential behind every candidate — is exactly the kind of
> agentic system that maps to my work. Autonomous agents with advanced context
> management, tool-calling, and long-term memory: this is my daily build surface.
> …
> Relevant to your stack: automaton (Rust substrate + Python DSL + MCP orchestrator) and
> igs-rust (64 MCP tools, 411 sources across 47 countries) …

A template draft (34 words):

> Subject: mcp for the Senior AI Engineer
>
> Hi, Harnham's Senior AI Engineer caught my eye.
> Most relevant proof: operant (…); holon (…)
> Would a short conversation be useful?

The difference is not length. The first names the company's actual product and maps it to
named work; the second could be sent to any company with two substitutions.

## A separate field-usage defect

At least one item stores an **internal status note** in `outreach_draft`:

> Applied via Ashby portal (Nov 2026 availability; UK Skilled Worker visa sponsorship
> required, honestly declared). All 5 custom questions tailored. Primary channel done.

That is bookkeeping, not a draft. The field is being used as a scratchpad, and anything
downstream that reads `outreach_draft` as "the message we will send" will send that.

## Why the trade was made, and what it cost

The determinism is defensible: R4 asks "did the row change?", and a model in the loop
makes that unanswerable. But the cost was never measured, and it is large: **147 words of
company-specific writing became 34 words of template.** Against a market that asks for
"concrete evidence of building and operating LLM-driven agent systems, beyond calling a
chat API" (Atlan), the template is the weakest possible artifact.

## Options

1. **Hybrid (recommended).** Keep the deterministic skeleton for idempotency, and add a
   model-written `opener` only. The opener is where company specificity lives; the
   subject/proof/cta can stay deterministic. Gate it on the existing R4 check by
   versioning: store a `draft_model` field and treat a model change as a new row.
2. **Deterministic company hook.** Add a real slot to `_hooks()` — e.g. the brief's
   `recon_angle`, or the company's product sentence — and render it. No model, but
   requires the brief to carry company-specific text it currently does not.
3. **Accept the template and raise volume.** Cheapest, and contradicted by the 0/42
   offer-to-rejection record.

## Correction to the round-4 claim

Round 4 said the ready-queue drafts were 16 mail-merge / 6 tailored. That measurement was
correct **for those 22 items** — they are all November items, i.e. post-regression. It was
wrong to generalise it to the corpus: corpus-wide the split is 53 template / 171
company-specific, because the older items still hold drafts from the model-written era.