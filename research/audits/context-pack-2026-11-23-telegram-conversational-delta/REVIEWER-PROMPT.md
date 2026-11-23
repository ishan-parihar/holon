# Prompt for the reviewer

A Telegram surface that carries an organization's work to its operator's phone. It renders one
digest and answers taps. The operator, who built it, says it is not working as a *conversation*.

Treat the pack's claims as CLAIMS TO AUDIT, not as ground truth. Where the pack does not carry the
evidence for a conclusion, say **not in evidence**.

## What you are auditing

One repository, one adapter, one bot. It has eight slash commands, nine navigation destinations,
four row actions and seven screens. **It calls no model anywhere.** Free text that is not an answer
to a pending question gets exactly one sentence back.

The operator's three complaints, verbatim:

1. "There are supposed to be two surface areas, but I can only see the dashboard one within the
   conversational bot token, and no conversational agent capabilities."
2. "Clicking any button, removes the entire dialogue, and throws a log like: `{"work": {"id":
   "tsk_01M82XY…", …}}`."
3. "The items on the list are not understandable… the lines are cropped at a hard-cap, why?"

The second is already diagnosed in E-EVIDENCE §2 and closed by a fix in F-ANALYSIS F-8. The third
has a proposed answer in C-ASK ASK-3. The first is the open question, and it is the one this round
is for.

## The four questions

**Q1 — the second surface.** Two readings are possible and they are not the same design:

- (a) surface B is a *different bot*, belonging to a different system, and the operator is
  entitled to one identity per system — a boundary and a decision, not a build;
- (b) surface B is a *mode of this bot*: a generated-reply loop over the same screens.

Decide which is coherent for a phone that is a control surface, and say why the other is not.
Then give the smallest thing that makes the phone feel like one product rather than two.

Note what "conversational" could mean here, because the pack does not settle it: answering a
question about the organisation, originating work, batching a decision, or simply being a
persona. The code supports the first two and not the last two, and C-ASK Q2 lists what each
would need.

**Q2 — what "conversational" would mean, and what "not understandable" means mechanically.** Take the three crops (96, 280, 2600) and
name the content they destroy on *this* instance. Then say whether the escape hatch — a button
labelled with an eye — is one a person would guess, and whether what it opens is actually the
whole text. If the design is wrong, name the number it should be derived from and the rule.

**Q3 — the destructive default.** `_edit` is the one function every tap goes through. It takes
`keys=None` as a default and its docstring says that "leaves its keyboard alone". Telegram has no
such state: a payload without `reply_markup` *removes* the buttons. The pack (F-ANALYSIS F-9)
explains it and gives the fix that shipped. Say whether the fix is right, and whether there is a
caller left that ships an empty keyboard by accident.

**Q4 — what to delete.** The surface has 22 distinct verbs — 8 slash, 9 nav, 4 row actions, 1 group action. Name the ones whose removal costs nothing.

## What a good answer looks like

- **A verdict on Q1's (a) vs (b)**, with the reason in one sentence and the smallest build named
  in the next.
- **A number for Q2** — either the cap that would survive a real subject on this instance, or a
  rule that derives it — plus whether the eye button is worth keeping.
- **A yes/no on Q3** plus any residual caller.
- **A deletion list for Q4.**

Rules for every figure: name its population, its basis and its evidence class. If you are reasoning
about a table you only see in this pack, say so. A finding that rests on a claim you could not
check is not a finding.