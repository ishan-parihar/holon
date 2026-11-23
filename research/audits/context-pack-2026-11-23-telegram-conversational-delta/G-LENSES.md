# G-LENSES — six instruments, each required to name a finding

Use each lens in order. A lens that produces no finding says "nothing" out loud; it does not skip.

## Lens 1 — the vocabulary census

Count what the surface can SAY, not what it can do. Every button label, every screen heading,
every sentence the adapter sends. Then ask: which of these would a person who has never seen the
kernel understand?

Name one label or sentence that fails, and say what a reader would think it meant.

## Lens 2 — the missing-verb test

For each of these, answer in one line: can the reader do it from the phone today, yes or no, and
if no, what is the smallest addition?

1. ask a question about the organisation in their own words
2. find one specific thing by name ("the migration incident")
3. see the whole text of something whose subject was cropped
4. do something to more than one item at once
5. undo something they just did
6. tell the difference between "nothing needs you" and "the kernel is unreachable"
7. know which bot they are talking to, and why there is another one

## Lens 3 — the crop audit

Three constants decide what a reader sees: 96, 280, 2600. For each, name the real content it
destroys on this instance and say whether the reader has a way to get it back. If the way back is
the 👁 button, say whether that button's label tells them so.

## Lens 4 — the two-surface test

The operator sees one surface where they expected two. Write the two sentences you would put in
the README: what surface A is, and what surface B is. If you cannot write the second without
inventing a feature, say that plainly — that is a finding, and it is the most valuable one in this
round.

## Lens 5 — the stale-code test

The serve imports the working tree. Name every way a reader can end up talking to code that is not
what is on disk, and say which of them the doctor now catches. If one is uncatchable, name it.

## Lens 6 — the subtraction test

For each of the 8 slash commands, 9 nav destinations and 4 row actions: if this were removed,
what would the reader lose? Name anything whose removal costs nothing. Those are the candidates
for deletion, and a surface with fewer, sharper verbs is easier to make conversational than one
with twenty.

## Output shape

For each lens: **finding** (one sentence), **evidence** (the file or figure it rests on), and
**what would change your mind**. If the pack does not carry the evidence for a finding, write
"not in evidence" rather than reasoning around the gap.