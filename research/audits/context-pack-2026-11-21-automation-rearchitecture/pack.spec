# Context pack — 2026-11-21 — the automation re-architecture's open decisions
#
# Build from the repo root:
#   python3 ~/.agents/skills/context-pack-review/scripts/context_pack.py build \
#     research/audits/context-pack-2026-11-21-automation-rearchitecture --spec pack.spec
#
# Every slice is an ANCHOR, never a line range: a positional range silently redirects when the file
# moves above it, and the pack would carry the wrong bytes with every gate green.
#
# SECTION ORDER IS THE ARGUMENT: what is settled, what is measured, what binds, what is open, what
# the answer must produce.

[A-STATE] the Chair's settled rulings for this re-architecture — the frame, not to be re-opened
research/audits/context-pack-2026-11-21-automation-rearchitecture/A-STATE.md

[B-EVIDENCE] the live estate and the two retry mechanisms, every figure re-derivable by the census script
research/audits/context-pack-2026-11-21-automation-rearchitecture/B-EVIDENCE.md

[C-LAW] the kernel laws, the design laws, and the standing constraints this design must survive
research/audits/context-pack-2026-11-21-automation-rearchitecture/C-LAW.md

[D-ASK] the five open decisions, each with its proposal and its falsifier
research/audits/context-pack-2026-11-21-automation-rearchitecture/D-ASK.md

[E-LENSES] the instruments each answer must pass through, and the output contract
research/audits/context-pack-2026-11-21-automation-rearchitecture/E-LENSES.md

[F1-BACKOFF] the breaker as it stands: a time ladder that never reads the failure class
holon/execution/service.py "@def backed_off..@def over_budget"

[F2-RETRY] the other ladder: attempt-counted, driven by a failed verification, also class-blind
holon/execution/work.py "@def _retry_or_fail..@def verify(self, ref"

[F3-CLASSES] the three vocabularies that are never joined
holon/core/vocab.py "@FAILURE_CLASSES = (..@DISPATCH_OUTCOMES = ("

[F4-Ceilings] the budget block R3 disarms but does not delete
holon/execution/service.py "@\"budget\": {\"max_running_per_dept\": 0..@\"notify\": {"

[F5-FIRE] the firing path: where a skip becomes an event nobody reads, and where next_run_at moves first
holon/execution/service.py "@def _fire_recurring..@def record_dispatch"

[F6-DUE] the scheduler: next_run_at advances inside take_due, before anything fires
holon/execution/schedules.py "@def take_due(self..@def record_outcome(self"