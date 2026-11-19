# DELTA — what landed on the architecture since it was specified, and what it found

The last round to look at this architecture as a whole was the 2026-11-16 audit. Since then the
repository took **85 commits**. This section is a fact table, not a narrative: each row names the
commit that closed it. Evidence class is `[PRIOR]` (the commit message is the artefact) unless a
row says `[LIVE]`.

## The two-drives programme, completed and then audited [PRIOR]

Seven specified items all landed, then a red-team audit found ten defects in the result — and
every finding was closed in the same programme (`052d64f` era; rows are commits, not intent):

- `3f768bc` Differentia + Assay + the three gates · `fd78639` the promotion ladder with an undo
  that undoes (`7deb5c6`: the undo survives a crash; one path holds one graft) · `3c5318e` the
  exploration rate counted each variation twice · `9244391` the census has a reader, second
  renderer deleted · `6dcf1ce` the census guard — stays off the heartbeat · `3a17690` memory
  expiry undoable from the command line · `a58b7cb` one question per cause, not two.

## Independent audit seams added since [LIVE]

- `6c5c85a` raises `telegram.{token,buttons,contract}` in `holon doctor` as **errors** — the
  Chair's dashboard surface is now a hard blocker, not a silence. Mutation-proved.
- `f1d1a2c` a restart no longer forgets what the tap surface was doing (offset advanced before
  the handler ran; the armed confirmation lived only in memory).
- `13ab2d5` the dashboard token was outside every backup; carried now, restored at 0600.
- `39bae01` `holon doctor` exits 1 when it has findings — the health screen read "no findings"
  BECAUSE of 23 errors; the surface now treats a JSON answer as an answer.
- `f0c6fe5` eight of nine nav buttons rendered a status screen; the button contract is now a
  cross-seam test, and `surface.vocab` is promoted from warning to **error** (`376c8f9`, tree
  has zero restatements).
- `3b7f7b3`/`54e3467` one renderer for the Telegram surface; a chunker that cannot eat the
  buttons; a single unbalanced backtick no longer destroys a message.

## Migrations widened after applied

- `a680c97` landed the vocabulary (`repair` stage) toward which migration `0032` had already
  been applied — the live instance had been refusing every kernel call since 2026-11-18T00:09
  because the CHECK accepted a word `vocab.py` did not know. [LIVE]

## Reading it

The delta is the argument this round probes: a system whose spec is executed end-to-end and then
red-teamed is a different thing from a spec left on paper. Whether the *shape* is right — not
whether the programme caught up — is what this round asks.
