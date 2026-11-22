# Reviewer prompt

This is the FIFTH round on this re-architecture. Rounds one to four found twelve instances of one
shape -- a reader asking about a different set than its writer records -- and all twelve were
closed. Rounds 41-54 then changed code nobody outside this session has seen.

Sections B and C are that code, extracted whole. Read them against D and E, which are the seam the
keys must agree with.

Section A has the three questions. The third asks you to rank what is left.

Two things I want from you that a diff review usually misses:

1. **The coverage check is a count, and counts are the only thing that catches a missing item.**
   Every per-item check in this repo was blind to the 62 orphan rows. If you think the check's own
   queries have a blind spot, that is the highest-value thing you can find here.

2. **The adopt command writes.** Report-only by default, but `--prune-orphans` issues a raw DELETE.
   If that is wrong, say so before anything else -- it is the one line in this pack that destroys
   data.

Rules: cite file and function; label each finding confirmed or plausible; name what would falsify
it. If a mechanism is sound, say so -- that is a result I will record.
