# Operational context — the job-outreach programme

**As of 2026-11-17 22:45 IST.** This is the handoff: what exists, what is live, what is broken,
what is proven, and what is waiting on you. Every claim below names a file, a command, or a
document where it can be checked.

---

## 1. The objective and the constraint

Land a role above $100K USD base for a candidate based in India with **no prior employment**,
whose evidence is a body of public infrastructure work.

**Standing constraint:** acquisition only. Nothing has been sent. No application, email, or
LinkedIn message has left this machine in this entire programme. That is deliberate and it is
enforced in code, not by intention: `connect_note.py` has no network import and an AST test
asserts it stays that way.

---

## 2. What was broken when this started, and is now fixed

Four defects made the job pipeline structurally unable to see its own work. All four are repaired
on the live instance at `/home/ishanp/holon`.

| # | defect | evidence before | after |
|---|---|---|---|
| 1 | `engine_lib.py` `POOL_ROOT` pointed at a deleted `organism/` tree | enrich 86 | **enrich 209** |
| 2 | a stale `/ventures/` path segment | apply 55 | **apply 155** |
| 3 | `decision_log.py` ran a CLI at import; `kb.py` imports it, argparse saw `kb.py`'s argv, `SystemExit(2)` before `main()`, so every KB read returned `[]` | track 31, outcome 15 | **track 61, outcome 42** |
| 4 | `kb_query` capped at 200 rows against a 571-item corpus | freelance enrich **0** | **freelance enrich 55, apply 30, track 50, outcome 4** |

Backups: `engine_lib.py.bak-phase0`, `decision_log.py.bak-phase0`.

Three monitors were also lying. `phase-evidence` exited 0 unconditionally; `check-invariants`
passed vacuously on an empty population; `check-drift` is a tautology that compares a retired
scheduler's pins and cannot be repaired because the `schedules` table has no provider/model
column. It is still a tautology. That is a decision for you: repoint it or retire it.

---

## 3. What was built

All of it lives in the instance at `/home/ishanp/holon`.

### 3.1 offer-desk — `capabilities/offer-desk/`

The candidate had **zero offers recorded and `offer_amount` empty in 567 of 571 items**, because
the field existed and nothing wrote it. This is the writer.

- `offer_record.py` — normalises a recruiter's words into components. Deterministic, no model.
  Handles `₹65,00,000`, `£120k`, "base 185k", "165-185k" as a range, and refuses a leading minus.
- `offer_score.py` — advisory verdict against the profile's comp model. **Changes no threshold.**
- `negotiation_brief.py` — the negotiation document, with levers ordered by what they reset.
- `test_offer_desk.py` — **33 tests**, including red-team guards for the three ways a parser can
  produce a confident wrong number: a leading dash reading as +$165,000, `165,000k` reading as
  $165,000,000, and "over 4 years" reading as four dollars.

### 3.2 posting-liveness — `departments/career-pipeline/scripts/liveness.py`

Nothing in the pipeline ever asked whether a posting was still open; `stale` is a *time* status,
not liveness. First full scan of 122 items: **67 live, 42 dead (34%), 10 blocked, 3 unknown.**
Two dead items returned **HTTP 200** with "no longer accepting" in the body. Runs daily at 06:30
via `holon-liveness.timer`, ahead of the 11:00 apply digest.

`blocked` never changes status. A 403 is not evidence a job closed.

### 3.3 addressability — `departments/career-pipeline/scripts/addressability.py`

`visa_eligible` was born `True` in `kb/kb.py:121` and never computed; 563 of 571 read true. This
derives it from the posting text with evidence.

### 3.4 outreach-ops — `capabilities/outreach-ops/` (1,057 lines, 142 tests)

The LinkedIn and mass-apply infrastructure. **Nothing sends.**

| file | role |
|---|---|
| `email_discovery.py` | 3-layer address discovery. Never invents an address; returns `None` with a reason |
| `apply_channels.py` | classifies each posting: `external_ats` / `easy_apply` / `email` / `portal` |
| `connect_note.py` | 300-char note drafting and validation. No network import, AST-enforced |
| `mass_apply.py` | batch queue builder. Dry-run default, submits nothing |

Measured on live data: 224 external ATS, 37 Easy Apply, 17 with a discoverable address, 290 portal.
Blocker histogram on the top 8: `posting_dead=42, manual_linkedin_session=34`.

Two traps it caught: `contact_name: not found` is a literal KB value (produced "Hi not —"), and
`job-boards.greenhouse.io` is Greenhouse, not the employer, so the pattern layer now refuses to
build an address on an ATS host.

### 3.5 proposal-writing — `~/.agents/skills/proposal-writing/`

A skill with a two-layer lint gate over slopmonster's `deslop.py` plus two rules it lacks:
em-dashes (absolute) and meta-commentary. Then it enforces a measured paragraph band.

The gate earned itself immediately: it flagged a 472-character paragraph and a 449-character one in
drafts I had already written, and it cried wolf twice on first run (`Subject:` is not
meta-commentary; "Hi Tenor team" is not a generic opener). I fixed the gate rather than the
prose, because a linter that flags correct writing gets ignored.

**Three proposals exist and pass at 5/5:** `proposals/tenor.md`, `limrun-sf.md`,
`limrun-istanbul.md`. They contain **zero numbers**, so every claim is checkable by reading the
linked repositories.

---

## 4. CI/CD wiring

| gate | what |
|---|---|
| **Bylaws units** | `offer-desk.toml`, `posting-liveness.toml`, `addressability.toml`, `outreach-ops.toml` |
| **Smoke checks** | 6 for the offer/liveness layer, 5 for outreach-ops, 1 for the classifier endpoint. All `critical = false` so a network flake cannot block dispatch |
| **Scheduled** | `holon-liveness.timer`, 06:30 daily, `Persistent=true`, `SuccessExitStatus=0 1` |
| **Tests** | 33 + 142 = 175 tests, stdlib `unittest` |

**A correction I owe you.** I reported "6/6 PASS" for the new smokes earlier. That was wrong: I
ran them as my own user, while the kernel runs them as `holon-agent-01m4sf0wr…`. As that user,
`capabilities/offer-desk` was mode `---` and all four checks were red in production. Fixed with
ACLs plus inheritance; `liveness.py` was also mode `711` and python needs read, now `755`. All
**29 career-pipeline checks pass as the agent user.**

`lead-kb` and `research-kb` are still red for the same ACL reason and are **not mine**. One
command each, on your word.

---

## 5. Research findings

### 5.1 The salary floor — `SALARY-FLOOR-RESEARCH.md`

**$100K is justifiable, but not as an ask.** Verified from the DOL's own prevailing-wage file
(`ALC_Export.csv`, 449,440 rows, joined to `Geography.csv`, Wage Year 2026-27):

| metro | Level I | Level II |
|---|---|---|
| San Jose | **$152,797** | $187,075 |
| San Francisco | **$137,093** | $165,131 |
| Seattle | **$111,613** | $143,104 |
| New York | **$109,845** | $137,717 |

In those metros an H-1B software developer **cannot lawfully be paid $100K**. The floor is below
the mandatory minimum, so holding it costs nothing.

The real risk is the lottery, not the salary: a Level I registration has ~15.3% selection odds
against ~61.2% at Level IV, so an entry-priced sponsorship is the worst-priced ticket available.
**I could not verify those DHS percentages** — network egress was down. Treat them as plausible,
not confirmed.

Recommendation: hold $100K privately, never state it; anchor **$140K base + equity**; prefer the
O-1B route (no lottery, no prevailing-wage determination).

### 5.2 Re-ranking — `RE-RANK.md`

Eight live roles scored with `d3-nano`. Specific Labs 0.69, Ello 0.67, NY MTS 0.67 lead;
Limrun SF last at 0.79 because of the Go gap. **The scores span 0.67–0.79 on a 0–2 scale with
confidence 0.50–0.68** — weakly discriminating, and not a reason to skip the highest-paying role.

### 5.3 Positioning — `POSITIONING.md` (71KB)

Corrects two numbers I had been repeating: operant is **7 crates, not 17**, and **88 registered
tools, not 68**. Three defects are flagged as needing repair before any application goes out:

1. operant's counts are stated three ways (7 vs 8 crates; 88 vs 94 vs "70+" vs 0 tools)
2. the portfolio's "1,379 MCP tools" badge is a **regex sum, not a tool count**, and reports
   operant as having zero tools
3. "production-grade" in the README contradicts "not a production-readiness claim" in ARCHITECTURE

---

## 6. Security incident, found and fixed 2026-11-17

**The headless agent browser was drivable from the public internet with no authentication.**

`~/.cloudflared/neo.yml` published `browseros-neo.ishanparihar.com` to `localhost:9010` with no
Cloudflare Access policy. The app authenticates callers by trusting loopback: it resets
non-loopback peers, allowlists the Host header, rejects any Origin. cloudflared defeated all three
at once by dialing localhost, rewriting Host, and sending no Origin. Anyone who knew the hostname
got a session in a browser holding the operator's signed-in cookies.

Verified independently before fixing: an unauthenticated `initialize` over the public hostname
returned HTTP 200 from a Cloudflare edge. The red-team subagent went further, called `tabs list`,
and received real tabs including a signed-in `talent.micro1.ai` session. It stopped at enumeration.

**Fixed:** ingress removed from `neo.yml` and from `main.yml` (which was unused by any running
unit, and therefore a landmine that only had to be started once). Both configs validate.

| check | result |
|---|---|
| `https://browseros-neo.ishanparihar.com/mcp` | **HTTP 000** (closed) |
| `https://browseros-neo-cdp.ishanparihar.com/mcp` | **HTTP 000** (closed) |
| `http://127.0.0.1:9010/mcp` | **HTTP 200** (agents unaffected) |

Backups: `neo.yml.bak-security-20261117`. To restore remote access, put Cloudflare Access in
front first and verify a challenge is issued.

**Residual, not fixed:** 9010/9011/9012/9013 bind `0.0.0.0`. The app resets non-loopback peers,
so this is defence-in-depth rather than an open door, but the bind should be loopback.

---

## 7. Other red-team findings — `BROWSEROS-RED-TEAM.md`

- **F1, the outage:** `initialize` is served by the MCP transport and needs no browser; browser
  tools sit behind a separate guard. The headed sidecar probed `[::1]:9185` because its config
  pinned `ports.cdp = 9185`, while Chromium listens on 9182. The retry fired every 30s at a dead
  port for **4 days 10 hours**. The pin had been wrong three times in eight days.
  **Fixed:** `ports.cdp` → 9182 (backup kept). The sidecar still holds the old value until
  `browseros-neo.service` restarts, so `opprecon recon` remains blocked until then.
- **Why 4 days went unnoticed:** `browseros-neo-health` probed only `initialize` — zero FAIL
  lines in 60 days across the outage. **Fixed:** the probe now checks Chromium's DevTools endpoint
  at the port the config names. It took three attempts; my first two probes were wrong and would
  have reported failure forever, which is as useless as passing forever.
- **`wait` reports timeout as success.** HTTP 200, `isError: false`, no `matched` field. Downstream,
  `opprecon core/browser.py:862-864` logs that into the recon evidence trail as `ok: true`.
- **Session isolation is advisory.** A third session that opened zero tabs read and wrote two other
  workers' pages by passing page ids to `evaluate`.
- **`~/.browseros/tool-output/` never cleaned:** 1,215 files, 159 MB, contains authenticated page
  bodies. No credentials found; permissions are 0700/0600.
- **`~/.local/share/bos/state.<pid>.json` leak:** 795 files, no reaper, and one live PID collision.

---

## 8. The decision-model lane — `MODEL-LANE.md`

`d3-nano` was already the `[classifier]` in `holon.toml`, but the skill's client refused it.
Added `d3-nano` and `d3-mini` to `LOCAL_MODELS` in `decide.py`; verified `noul` at p=0.64 and
`choice` picking `ashby` at p=0.82. Added an `classifier endpoint` smoke check, because the lane
is deliberately single with no fallback and nothing was watching it.

`d1:2b` remains in `departments/community-loo/` scripts, left alone: swapping a model under a tuned
rubric silently changes its scores.

---

## 9. What is waiting on you

| # | decision | my read |
|---|---|---|
| 1 | **Salary floor.** Hold $100K privately, anchor $140K base + equity? | Your research supports it; the $60K in the profile is a leftover India-remote anchor |
| 2 | **Approve the three proposals?** | All pass the gate, contain no unverifiable claims |
| 3 | **Restart `browseros-neo.service`?** | Needed to clear the 4-day outage; costs the signed-in headed session |
| 4 | **Fix `lead-kb` / `research-kb` ACLs?** | One command each, not my capabilities |
| 5 | **Retire `check-drift`?** | It is a tautology and cannot be repaired without a schema change |
| 6 | **Restore remote browser access with Cloudflare Access?** | Only if you need it |

---

## 10. How to verify any of this

```sh
H=/home/ishanp/holon; PY=/home/ishanp/organism/mcp-venv/bin/python

# the repaired pipeline
$PY $H/capabilities/infra/scripts/engine_lib.py phase-evidence --domain job --phase enrich
$PY $H/capabilities/infra/scripts/engine_lib.py check-invariants --domain job

# the new capabilities
$PY $H/capabilities/offer-desk/test_offer_desk.py          # 33 tests
cd $H/capabilities/outreach-ops && $PY -m unittest discover -s . -p 'test_*.py'   # 142 tests
$PY $H/departments/career-pipeline/scripts/liveness.py scan --domain job --min-score 40

# the proposals
for f in $H/docs/design/2026-11-16-job-outreach/proposals/*.md; do
  $PY ~/.agents/skills/proposal-writing/scripts/lint_proposal.py "$f"; done

# the security fix
curl -s -o /dev/null -w '%{http_code}\n' https://browseros-neo.ishanparihar.com/mcp   # 000
curl -s -o /dev/null -w '%{http_code}\n' http://127.0.0.1:9010/mcp                     # 200

# the decision model
$PY ~/.agents/skills/decision-models/scripts/decide.py --model d3-nano --question noul \
  --instructions "Is this about hiring?" --input "We are hiring."
```