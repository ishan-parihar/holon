# Verification of the review round, 2026-11-21

Reviewer: Hydrogen at xhigh, `RESPONSE.md`. Every finding re-checked against the tree
before adoption — a reviewer's finding is a hypothesis about the artefacts, not a verdict.

## Q1 — which rulings does the new evidence change: **unchanged**

Reviewer says all 16 rulings stand. Verified: R7 (explicit migrations) is still unmet —
`0011_dream_lease.sql` rides on DB open exactly as `0032` did. R3 (mint AD-007) is
**not** satisfied by binding AD-006, because binding is a property of the old record, not a
superseding one. Adopted as stated.

## Q2 — is "fully bound" the same as "enforced": **not in evidence** → CONFIRMED, and worse

The reviewer could not prove invocation from the pack. Measured after the round:

- `holon lint` rule `ad.binding` reads the instance's own `holon.toml` and reports a binding
  that names no `[checks.class]` entry there. It was **failing on AD-006**: the instance
  declared four checks (`gate-closed`, `no-organism-path`, `units-answer`, `single-writer`)
  and not `four-axes-current`.
- So the AD was bound to a script the heartbeat never ran. **Fixed**: registered
  `[checks.class.four-axes-current]` in the instance config; the invariant runs and exits 0.

**AND THE REVIEWER FOUND A REAL BUG IN THE INVARIANT ITSELF.** Claim: lines 53–64 "silently
exit 0 if an unexpected extra `current` axis is added, contrary to lines 15–16". Reproduced:
adding a fifth `current` axis printed "four axes current, 9 total; AD-006 holds" and exited 0
— asserting the number it had just shown to be false. The script asked "is each ratified axis
current" and never "is anything else current". Fixed, and it now exits 1 naming the extra axis.

## Q3 — register drift: **not in evidence**

The reviewer proposes that each `open` register row declare completion probes and that the
`register` pack flag rows whose probes all exist. Adopted as the shape of the fix; the M3 half-built
case (0009 present, lease missing) is exactly why probes must be plural. Not implemented this round.

## Q4 — 215 warnings on 0 errors: **not in evidence**

Correct. No per-rule diff existed. Measured since: 110 `record.status`, 63 `scrub.home`,
30 `record.topic`, 6 `genome.W006`, 5 `genome.W014`, 4 `reference.unclassified`, 1 `ad.binding`.
The `ad.binding` one is now closed (above). The rest are the operator's.

## Q5 — what is mis-ranked: **changed**, and the correction was right

The reviewer's argument: §6 (the incident) must move above K1–K5 because `git checkout -- .`
reverted the very files behind K2, K5 and K4. Adopted — the incident outranks them because it
damaged the substrate the other rows are measured on.

The reviewer also argued K3 and K5 must precede K2 and K1, **and that K5 contradicts K2**.
Verified: K2 says "port the lane-keyed version"; the live instance's own config pins per-MODEL
thresholds with the comment "never compare a pplx number against a d3 threshold". The reviewer
was right that they contradict, and the live config settles it in favour of the model key.
Fixed that way (`4c2de38`).

## The closing question — the most valuable thing in the round

"Does any unit in the live `$HOLON_HOME` instance currently configure a decision lane and reach
`service._judge`?" Answered: **yes**. The live classifier is fully configured, `decider.on` is
True, **40 judgments are on record**, and the expression `judge` evaluates raised
`AttributeError: 'Decider' object has no attribute 'pass_bar'`. `post_execute` runs inside the
heartbeat tick with nothing above it.

My own audit had that bug filed as K2/K5 — "a design choice to reconcile". The round showed it
was an **active production crash**. Fixed and verified against the live instance.
