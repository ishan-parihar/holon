# ASK — the curation decisions this round must settle

The profile sections exist and are populated. The question is no longer "what is
missing" — it is **what goes where, and what must not appear twice**.

## A1 — The tenure claim: what is the final wording?

Four candidate positions have been taken and rejected in turn:

| candidate | fate |
|---|---|
| `7 Yrs Exp` | rejected — true of the wrong thing; contradicted by `2 yrs 9 mos` below it |
| `7 yrs engineering, 3 building agent systems` | rejected — "engineering" imports the architecture/software confusion |
| `3 yrs in software` | current, unchallenged |
| no years figure at all | untested |

Settle it. Consider that LinkedIn computes tenure from dates regardless of the
headline, that a recruiter reads the headline and then scrolls, and that the
operator has now objected twice to a phrasing that overclaimed.

Deliverable: the exact final wording, and what it costs against each lane.

## A2 — Repo placement: which section owns which repository?

The same repository can appear in **four** places: About (bullet), Featured (card),
Projects (entry), Experience (bullet). Every duplicate is a line that must be
maintained twice and can drift.

Twelve `key_projects` exist. Decide the allocation:

- which three are **Featured** (and why those three)
- which go in **Projects**, and how many is too many
- which appear in the **About** bullets
- which appear in **Experience** bullets
- which appear in **none** of them

State the rule that governs placement, so a thirteenth project has an obvious home.

## A3 — About versus Experience: who says what?

The About and the Experience descriptions will both describe the same work. Where is
the line? Options:

- About carries the **narrative** (what I build, for whom), Experience carries the
  **evidence** (dates, repos, counts) — no overlap by construction
- About carries the **pitch**, Experience carries the **job description** — overlap
  tolerated because they are read at different depths
- some other split

Pick one and say what it forbids you from writing in each.

## A4 — Skills: how many, which three pinned?

LinkedIn allows 50, pins 3, weights the first 10. The profile currently carries 10+
skills including `Prompt Engineering`, which the prior round advised dropping.

Decide: the pinned three, the first ten in order, the total count, and whether
`Prompt Engineering` goes. Consider that a skill list is also a claim — every entry
invites "where did you use that?"

## A5 — The anti-redundancy audit

Given A2–A4, name **every place the same fact appears more than once** and rule on
each: keep both because the audiences differ, or cut one because it will drift.

This is the load-bearing question. A profile where the headline, About, Featured,
Projects and Experience all say "7,168 tests at ca33d4c" is five copies of one
number, and the day it changes, four of them are lies.

## A6 — What does the profile still structurally fail at?

Given three roles, one of them architecture, a non-CS degree, and 2 yrs 9 mos of
AI-titled work: which role families will still not convert, and is that acceptable
or does it need a different move (different title, different lane emphasis, a
deliberate omission)?

---

**Output contract.** For each of A1–A6: a **finding** (what is wrong and what it
costs), a **recommendation** (the exact wording or placement), and the **evidence in
this pack**. End with the single change that does the most work, and a list of what
to leave alone.
