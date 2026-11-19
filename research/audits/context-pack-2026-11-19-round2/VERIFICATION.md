# VERIFICATION — what survived the round, and what the round actually was

A context-pack round opened 2026-11-19 from the **Hydrogen venue**
(`aistudio.google.com`, `gemini-4-hydrogen` at `xhigh`, URL context + search grounding on,
reply archived from page 207). Pack: 85,713 B, seven sections, sent inline at 06:16:03.

**Every finding below was re-checked against the artefacts before adoption.** The four bins are
kept separate, per protocol: *their finding from the pack* / *their finding from a cited
source* / *my finding prompted by theirs* / *unknown*.

## The reviewer's verdict

> Verdict: **mixed**, because Holon builds deliberate kernel invariants (Work._set
> hash-chaining, contract.py/schemas/, surface.vocab, and mutation-proved doctor dashboard
> gates) that are undermined in practice by contradictory layer specs, an unaudited 42,253-line
> import graph containing an 8,645-line vendored genome.py, default-off OS isolation, holon
> lint --strict passing with 217 live warnings, and bypassable checks like AD-004.

That sentence is the round's thesis. The verification pass below decides which half of each
clause survives.

## Confirmed — theirs, from the pack, verified against the artefact

**C1. Contradictory dependency directions; drivers/isolation misplaced in the diagram.**
`docs/ARCHITECTURE.md`'s diagram drew `drivers/` and `isolation.py` inside the *adapters/*
subgraph while its own table assigns both to `holon/execution/`, and drew `ISO --> WDB`
(claiming isolation.py writes work.db). `holon/execution/isolation.py`'s own docstring says it
exists so a body **cannot** "write work.db directly" — the arrow is the opposite of the module.
The pack's own `C-ASK.md` additionally stated the reverse of ARCHITECTURE.md's arrow chain
(`integrity → capabilities → execution` vs `execution → {capabilities, integrity}`).
**Verdict: confirmed. Fixed this session:** diagram now places drivers/isolation in the kernel
subgraph, `ISO --> WDB` is gone, and the spawn/relay edges read the way the module does.

**C2. `repair` omitted from both architecture docs while live.** `grep -c repair` →
**0** in `docs/ARCHITECTURE.md` and `docs/CONTRACT.md`, while the instance carries
`ready stages: … repair=23`. A reviewer arriving from the docs cannot know the stage exists.
**Verdict: confirmed. Fixed this session:** pipeline text and the CONTRACT stage table and
`HOLON_STAGE` list now name `repair` with its result shape.

**C3. The import graph is unaudited and ungated.** `holon/integrity/lint.py` has no
import-direction rule (grep: no `import_graph`/`layer`/`dag` pack); the pack carried a file/line
census, not one `.py` file. Whether `capabilities/` imports `execution/` is therefore
**unknown from the pack** — the reviewer correctly binned it `not in evidence`.
**Verdict: confirmed as a gap. Filed, not fixed** — an AST import-direction pack is the
smallest gate that closes it (see F1).

**C4. `holon lint --strict` passes with 217 warnings while AGENTS.md demands
"zero errors and zero warnings".** Measured 2026-11-19: 0 errors / 217 warnings
(103 `record.status`, 97 `scrub.home`, 11 `genome.*`, 10 `record.topic`, 2 `scrub.chat`).
The 97 `scrub.home` findings are **real `/home/ishanp/` paths in tracked files** (TODO.md,
`docs/design/*.md`) — the universal repo carries operator paths, exactly the class Law 10
forbids, and the gate reports it without failing.
**Verdict: confirmed, and it is the round's most load-bearing finding.** The gate's contract
and its exit code disagree. Resolution is a Chair-level decision (make `--strict` fail on
warnings, or clear the 217 and keep the promise) — filed as an open question, not changed
unilaterally.

**C5. The tick has no exclusive lock, and CONTRACT.md names two invokers.** CONTRACT.md §5:
"Whatever runs the heartbeat — the systemd timer, or a harness that embeds it (the operant
gateway's clock organ) — a successful `holon tick` writes … `<home>/.clock/last_tick`
(one integer, best-effort …)". Two documented invokers, one best-effort stamp, no lock.
**Verdict: confirmed as a hardening gap. Filed (F2).**

**C6. AD-006 has no binding/falsifier.** AD-001..AD-005 each carry a `binding:`/`falsifier:`
pair (or, for AD-005, `binding: ""` with a meta-invariant explanation); AD-006 carries
neither, and sits in the same `docs/decisions/` corpus.
**Verdict: confirmed. Filed (F3)** — a schema check for the AD frontmatter is the smallest fix.

## Refuted — theirs, from the pack, contradicted by the artefact

**R1. "isolation.off is only a warning."** `holon/integrity/doctor.py:45`:
`add("error", "isolation.off", "agents run as the kernel's user…")`. The reviewer read
ARCHITECTURE.md's "warns until it is on" and trusted it over the code. It is an **error**, and
the heartbeat's doctor phase turns errors into incidents — the "silent daily surface" claim
fails with it. *Not adopted.* (The residual doc drift — ARCHITECTURE.md says "warns" where the
code says "error" — is filed under C1's doc fixes.)

**R2. "Abstract sockets have no peer authentication."** `holon/execution/isolation.py:53-54`
implements `peer_uid()` via `SO_PEERCRED`; lines 106 and 264 gate both the runner and the
broker on `peer_uid(conn) not in allowed_uids`. The "any local user can connect" premise is
false. *Not adopted.* (Whether the runner **fails closed** when unreachable remains worth an
audit — the reviewer's `not in evidence` stands, and the `test_isolation_redteam` failure is
real, but it is not the peer-auth defect described.)

**R3. "AD-001..AD-004 have zero bindings; a stub `noop = ["true"]` passes AD-005."** The live
instance's `holon.toml` carries all four: `[checks.class.gate-closed]`,
`[checks.class.no-organism-path]`, `[checks.class.units-answer]`, and the single-writer check.
The pack did not carry `holon.toml`, so the reviewer inferred absence from the AD prose — the
pack's coverage gap, not the system's. *Not adopted.* (Whether `guards.empty` catches an
*empty* commands list is a separate, smaller question — filed with F3.)

**R4. "scripts/genome overlaps holon/vendor/genome.py (duplication)."**
`tests/test_kb.py:164-173` asserts `scripts/genome` **is a symlink to**
`holon/vendor/genome.py`, and `holon/capabilities/kb.py` drives the vendored CLI (pinned).
There is one copy, pinned, with a guard on the link. *Not adopted as duplication.* The
reviewer's underlying observation — the file is 20.5% of the kernel and undocumented in the
layer table — survives as a **documentation gap** (the table should say what vendors it), not
an architectural one.

**R5. "The api_version 5 heading contradicts v4 body prose."** The live DB reads
`api_version = 5`; the body's "v4 (migration 0015)" is the version-*history* paragraph
explaining why v4 was additive. The heading is right. *Not adopted.*

**R6. "[budget] = 0 disables caps" / "trust_harness_read_only skips fingerprinting" as silent
bypasses.** Both are documented defaults/opts-in: `# 0 = no cap` is the config's own comment
(service.py:366), and the fingerprint guard runs unless `[planner] trust_harness_read_only`
is explicitly set true *and* the driver declares `read_only_enforced` — the documented
"trust the harness" trade (service.py:2962, drivers.py:16-18). *Downgraded to a
documentation nit:* the trade deserves a line in BYLAWS §6, not a code change.

## Not in evidence — theirs, correctly binned, unaudited this round

**N1. `isolation.py`'s fail-closed behaviour when the runner is unreachable.** The file has
error paths (`_isolation` returns `isolation.runner` errors), but whether every path fails
closed rather than falling back is a full read of 1,426 lines — not done this round.

**N2. Whether the daily digest surfaces doctor warnings.** The heartbeat opens incidents on
doctor **errors** (AGENTS.md: "a failing check opens an incident and reaches the Chair"), and
`isolation.off` is an error — so the Chair is reached. Whether non-error *warnings* ever
surface on a daily channel is a digest-template question, not in evidence.

**N3. The paperclip comparison's details.** The repo exists (HTTP 200, "The open-source app
everyone uses to manage agents at work"); the CVE number and `maxReviewRounds = 3` come
through Google grounding redirects and were **not** re-fetched at the primary source this
round. The *structural* comparison (control-plane-over-harnesses vs single-machine SQLite
kernel) is consistent with the repo's self-description. The specific figures are **unverified**
and are not adopted as facts.

**N4. The 9 failing tests' attribution.** My EVIDENCE attributed them to concurrent sessions
by module; the reviewer's critique — that attributing red tests is itself an evidence-hygiene
problem — is fair. The modules (`test_token_economy`, `test_playbooks`,
`test_isolation_redteam`, `test_integrity.Lint`) are genuinely other sessions' in-flight work,
but the tree carries red tests and CI is advisory (AGENTS.md's own words). **Adopted as a
standing note**, not a code change.

## My own findings, prompted by theirs

**M1. The pack carried my synthesis in `C-ASK.md` and it contradicted the artefact.** The
reviewer caught the reverse arrow chain because I wrote it. The skill's rule — "keep the
pack's own framing out of its evidence" — was violated by my own C-ASK, and the round
demonstrated why: a reviewer audits what the pack states. Future rounds: C-ASK states the
*decision*, never the *direction*; the direction lives in ARCHITECTURE.md alone.

**M2. The `--strict` promise needs a ruling, not a patch.** Three coherent resolutions exist
(make warnings fail, clear the 217, or amend the law to "zero errors"); each is a different
policy with different costs. Filed as the round's one Chair question.

## Adopted — filed for action

| id | finding | smallest fix | owner |
|---|---|---|---|
| F1 | no import-direction gate (C3) | an AST pack in `lint.py`: parse `holon/**/*.py`, assert no edge violates `cli/mcp → execution → {core, capabilities, integrity}` and `capabilities ↛ execution` | kernel |
| F2 | no tick lock (C5) | exclusive non-blocking `flock` on `$HOLON_HOME/.tick.lock` around `holon tick` | kernel |
| F3 | AD-006 lacks binding; AD frontmatter unchecked (C6) | extend the AD schema check: every `AD-*.md` carries `binding:`/`falsifier:` or an explicit `meta-invariant` marker | integrity |
| F4 | `--strict` passes on 217 warnings (C4) | Chair ruling: fail-on-warnings vs clear-the-backlog vs amend the law | Chair |
| F5 | 97 `scrub.home` paths in tracked files (C4) | a scrub pass over TODO.md + `docs/design/*.md` replacing `/home/ishanp/` with `$HOLON_HOME` | docs |
| F6 | genome.py undocumented in the layer table (R4 residue) | one row in ARCHITECTURE.md's "Where things live": what vendors it, what pins it | docs |

## What the round actually was

A fresh-context audit of the **kernel architecture** — not the career-pipeline department
(that was round 1, which collided with a concurrent session; its own record stands). Round 2
asked whether the architecture is *architected or accumulated*, and the reviewer answered
**mixed**: the invariants are real and mutation-proved, but the *documents that state them*
contradict the code and each other, the import graph is unaudited, and the gate that promises
zero warnings passes on 217.

The verification pass matters more than the verdict: of 14 findings, 6 were confirmed against
the artefacts (two fixed on the spot), 6 were refuted by the code, and 4 were correctly
unknowable from the pack. A round that produced confident paraphrase would have adopted all
fourteen; this one adopted six.