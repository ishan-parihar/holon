# Reviewer prompt

This is the THIRD round on the same two files. Rounds one and two found seven defects between them;
rounds 33-34 closed the last three. Your job is narrow and specific.

**Question 1 is the important one.** The recurring defect across all seven was a reader asking about
a different population than its writer recorded -- a gate keyed on one thing, read as another; a
lifecycle row keyed by a schedule id, queried by a work id. I have now closed seven instances. Read
`breaker.py` and `lifecycle.py` END TO END and tell me whether the shape is gone. If you find an
eighth instance, that is worth more than any comment on the fixes.

**Question 2 asks about the fixes themselves.** Two of them changed semantics in ways that could be
wrong:
- the claim join now excludes a whole work when one stage is gated, and accepts two subject keys;
- `subject_key_for` now raises for any missing row.

Name a caller that breaks, or a legitimate pattern the new rule forbids, if one exists.

**Question 3 asks what is next**, ranked by who it hurts. The ordering I have been using is:
stops healthy work > lets broken work run > audit. Challenge it if it is wrong.

Rules: cite file and function; label each finding confirmed or plausible; name what would falsify it.
