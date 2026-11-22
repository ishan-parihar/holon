# RAW-NOTE — this round is MANUAL, not sent by the tool

The operator is posting this pack by hand into a fresh reviewer chat. That changes
what the round directory has to carry:

- `PACK-AS-SENT.md` is the **message body**
- `REVIEWER-PROMPT.md` is the **instruction** (paste first, or after — the reviewer
  should see the pack as data and the prompt as the task)
- `RESPONSE.md` is where the reply must land for verification

There is deliberately **no `SEND.log`** from `context_pack.py send`, because nothing
was sent by the tool. The drift gate excludes a round only on a send record, so this
round stays subject to the drift check — which is correct: a manually posted pack is
still a claim about live sources, and it should still be held against them.

## Before you post

1. Confirm the pack's first lines say `LinkedIn profile architecture review`.
2. Confirm `REVIEWER-PROMPT.md` is the instruction and `PACK-AS-SENT.md` the body.
3. After the reply arrives, write it to `RESPONSE.md` **verbatim**, then run the
   verification pass (does the cited key exist? is the population right? recompute
   any arithmetic?).

## Provenance of the delta

B-DELTA was read live from `linkedin.com/in/ishan-parihar/` on 2026-11-23 over
BrowserOS neo, signed in as the profile owner, and cross-checked through a second
route (`/overlay/about-this-profile/`). It is a transcription of the rendered page,
not a recollection.
