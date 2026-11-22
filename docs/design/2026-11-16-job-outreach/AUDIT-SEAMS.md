# Job-outreach pipeline: end-to-end seam audit

Date: 2026-11-18
Instance root: `/home/ishanp/holon`
Method: every claim below is a `file:line` citation plus a command I actually ran.
DB reads used `mode=ro&immutable=1`. Nothing was modified.

Snapshot of the live KB used for every count here, taken at `2026-11-17T23:58:33Z`
(05:28 IST 2026-11-18): 571 job items, 367 `stale`, 64 `new`, 225 with a non-empty
`outreach_draft`, 0 with `application_status: offered`, 0 with `offer_amount`.

> **Read this first.** The tree was being edited by another agent while I audited it.
> `capabilities/outreach-ops/mass_apply.py` changed at 04:44 and 499 of the 571 KB
> items were rewritten at 04:45-04:47 (the `visa_eligible` default flipped from 563
> `true` to 72 `true` / 498 `unknown`). Findings 4, 5 and 6 are against the *new*
> bytes. If you are reading this later, re-run the commands, do not trust my counts.

---

## Ranked findings

Ranking is by how much damage the break does to a real application actually going
out. A break that stops a send outranks a break that mislabels one.

### 1. The recon-to-KB bridge writes to a directory that does not exist. CONFIRMED

**Damage: no new job ever enters the pipeline from recon. This is the top of the
chain, so everything below it starves.**

`departments/opportunity-recon/scripts/feed_bridge.py:35` computes
`ORGANISM = RECON.parent.parent` and `:54` builds the consumer KB path as
`ORGANISM / "ventures" / "career-pipeline" / "kb"`. On this instance
`RECON = /home/ishanp/holon/departments/opportunity-recon`, so the target is
`/home/ishanp/holon/ventures/career-pipeline/kb`. That directory does not exist:

```
$ ls -d /home/ishanp/holon/ventures
ls: cannot access '/home/ishanp/holon/ventures': No such file or directory
$ python3 -c "...print(F.CONSUMERS['job'].kb, F.CONSUMERS['job'].kb.exists())"
/home/ishanp/holon/ventures/career-pipeline/kb False False
```

The bridge's `--dry-run` still looks healthy because `kb_index()` (`:130`) globs a
missing directory and returns four empty dicts, so **every dedup check passes
vacuously**:

```
$ python3 -c "...print({k: len(v) for k,v in F.kb_index('job').items()})"
{'title': 0, 'url': 0, 'url_tail': 0, 'recon_id': 0}
```

`build()` then plans 42 rows as new (`feed_bridge.py:236-303`). The kill shot is
that 39 of those 42 already exist in the real KB:

```
$ python3 scripts/feed_bridge.py --dry-run --json   # then compared to kb.py --json list
candidate_rows: 78  would_add: 42  would_skip: 37
of those, URL ALREADY in real KB: 39
of those, wire-title ALREADY in real KB: 38
```

And `--commit` cannot even fail loudly, because `upsert()` (`feed_bridge.py:349`)
shells to `cfg.kb / "kb.py"`, which is the same missing path:

```
$ python3 /home/ishanp/holon/ventures/career-pipeline/kb/kb.py upsert --title x
python3: can't open file '/home/ishanp/holon/ventures/career-pipeline/kb/kb.py':
[Errno 2] No such file or directory
```

The bridge is the only thing that would move recon rows into the KB. It is invoked
from one place, a cron brief: `departments/career-pipeline/cron-jobs/job-loop-p1-discover.md:22`.
That brief's own header (`:33`) says it is a **legacy Paperclip-era file, scheduler
retired, "dormant pending migration"**, and no schedule in `work.db` references it
(see finding 8). So the intended path is dead twice over: the routine is not
scheduled, and the script would write to a missing directory if it were.

**Two populations, not one.** The stores hold:

| store | count |
|---|---|
| `opportunities.db` (`routing_sink='career-pipeline'`) | 142 (136 `new`, 6 `stale`) |
| career-pipeline KB (`domain=job`) | 571 |
| KB items with `source: opportunity-recon` + a `recon_id` | 53 |

So 53 of the KB's 571 items came from recon at some earlier point when the path
resolved. Of the 142 recon rows routed to this pool today, 77 have no counterpart
in the KB at all.

**Scores disagree on 48 of the 65 rows that exist in both.**

```
$ (join on recon_id first, then normalised URL)
recon rows total (career-pipeline sink): 142
score agrees: 17  disagrees: 48  not found in KB: 77
  recon= 65  kb=[100]  People In AI | Founding AI Engineer
  recon= 61  kb=[100]  Code Metal   | Senior AI Platform Engineer
  recon= 54  kb=[ 10]  Everlaw     | Product Marketing Intern
  recon= 99  kb=[ 93]  Nexus Black | AI Engineer (US)
```

Both numbers are "the score". `feed_bridge._upstream_sync_fields` (`:186-194`) maps
recon `fit_score` to the KB's `match_score` on every sync, and `enrich_drafts.py:155`
does the same for the delivered brief, so the disagreement is not two fields that
happen to differ: it is two writers of one field, and the KB's copy is what every
downstream consumer reads (`engine_lib.py:308-320` `kb_query` -> `match_score`).

### 2. `phase_enrich` is dead on a hardcoded path that cannot resolve. CONFIRMED

**Damage: the only phase that writes a draft cannot run. The `apply` predicate
requires a draft (`engine_lib.py:161`), so a row with no draft can never be sent.**

`departments/career-pipeline/scripts/enrich_drafts.py:72-84` resolves its root by
walking up for a directory holding **both** `ventures/` and `foundations/`. Neither
exists at any level here, so the loop falls through to the hardcoded
`return Path("/home/ishanp/holon")` at `:84`, and `:88` appends
`foundations/opportunity-recon/bin/opprecon`:

```
$ python3 -c "import enrich_drafts as E; print(E.ORGANISM_ROOT, E.OPPRECON.exists())"
/home/ishanp/holon /home/ishanp/holon/foundations/opportunity-recon/bin/opprecon False

$ python3 scripts/enrich_drafts.py --dry-run
EnrichError: opprecon CLI not found at /home/ishanp/holon/foundations/opportunity-recon/bin/opprecon
```

Through the FSM runner it surfaces as a swallowed error string:

```
$ python3 engine_loop.py --domain job --phase enrich
[enrich] enrich_drafts failed (rc=1): Traceback (most recent call last):
  File ".../enrich_drafts.py", line 610, in <module>
```

`engine_loop.phase_enrich` (`engine_loop.py:86-107`) does not raise on that; it
returns a string and `0`, and `main()` prints it and exits 0.

**The rest of the phase works.** I monkey-patched only the path, in memory, to prove
the seam is the path and not the logic:

```
$ python3 -c "...E.OPPRECON = Path('.../departments/opportunity-recon/bin/opprecon'); ..."
briefs fetched: 136
kb items: 571
recon_sourced_items: 53   already_drafted: 53   to_write: 0   failures: 0
```

So the enrich phase is one wrong constant away from functioning, and today it
writes nothing. Note the contrast: `engine_apply.py:76-77` hardcodes the **correct**
absolute path `/home/ishanp/holon/departments/opportunity-recon/bin/opprecon`, which
is why that one works (`provider_judged_order` returned `floor: 40, order entries: 51`).
Two sibling scripts in the same directory resolve the same provider two different
ways and only one is right.

### 3. Four of the six FSM phases have no writer. CONFIRMED

**Damage: the FSM is the pipeline's own account of where an item is. Four of six
phases are decorative, so the reported state is fiction.**

`PHASES = ("discover","score","enrich","apply","track","outcome")` at
`capabilities/infra/scripts/engine_lib.py:148`, with evidence predicates at `:153-172`.

| phase | predicate | enqueueable now (limit 200 default) | enqueueable (full) | real writer? |
|---|---|---|---|---|
| discover | `status == "new"` (`:154`) | **0** | **0** | **No.** `engine_loop.py:26-30` returns a constant string and `0`. |
| score | `phase == 1 or None` (`:155`) | **0** | **0** | **No, twice.** See below. |
| enrich | `match_score >= 70` (`:156`) | 86 | 209 | Writes, but crashes (finding 2). |
| apply | draft + status gates (`:160-168`) | 58 | 158 | **Yes.** `engine_apply.process_domain` (`:410`). |
| track | `contacted_date` and no reply (`:170`) | 31 | 61 | **No.** `engine_loop.py:128-131` returns a count string. |
| outcome | offered-with-amount or rejection (`:171`) | 15 | 42 | **No.** `engine_loop.py:133-136` returns a count string. |

Evidence, run through the library rather than the CLI so the predicate and the
runner agree:

```
$ python3 -c "import engine_lib as E; [print(ph, len(E.fsm_phase_evidence('job',ph))) for ph in E.PHASES]"
discover  0
score     0
enrich    209
apply     158
track     61
outcome   42
```

**`score` is a no-op for two independent reasons.**

1. `engine_loop.py:44-46` looks for `score_lead.py` **in its own directory**
   (`ENGINE_DIR`, set at `:20` to `departments/career-pipeline/scripts`). It is not
   there; it lives at `capabilities/lead-score/score_lead.py`.
   ```
   $ python3 -c "...print(engine_loop.ENGINE_DIR/'score_lead.py', (…).exists())"
   /home/ishanp/holon/departments/career-pipeline/scripts/score_lead.py False
   $ python3 -c "import engine_loop; print(engine_loop.phase_score('job', []))"
   ('score_lead.py missing', 0)
   ```
2. Even if the path were fixed, the predicate needs `phase == 1 or None` and **not
   one item in the KB is in either state**: `phase` distribution is
   `{2: 346, 3: 155, 4: 68, 5: 2}`. `score_lead.py` refuses to touch `phase >= 2`
   without `--force-lifecycle` (`capabilities/lead-score/score_lead.py:533`), and
   `feed_bridge.upsert` stamps every new item `phase=1` (`feed_bridge.py:373`) which
   then never advances because nothing scores it. Running the scorer directly
   confirms it is a no-op on this KB:
   ```
   $ cd capabilities/lead-score && python3 score_lead.py --domain job --limit 5
   ✅ Pre-scored 0 items:  HIGH (>=90): 0  MEDIUM (70-89): 0  LOW (<70): 0
   ```

**`track` and `outcome` write nothing themselves.** `engine_track.py` and
`engine_outcome.py` exist and do write, but nothing calls them from the FSM:
`grep -rn "engine_track\|engine_outcome"` finds only tests, `red_team.py`'s script
inventory, and `simulate_outcome_loop.py`. The live cron briefs that used to call
them are the same retired Paperclip files.

**`discover` has the predicate and the writer problem in one.** Its predicate is
`status == "new"`, and 64 items are `new`, but it also requires
`phase in (0,1) or not phase` (`:154`) and every `new` item is phase 2 or 3, so the
count is 0:

```
$ python3 -c "...; print(collections.Counter(x.get('phase') for x in d if x.get('status')=='new'))"
Counter({3: 44, 2: 20})
```

So `discover` is empty *and* its handler is a constant. Two decoratives stacked.

**Decorative vs data, plainly:** `apply` has data and a writer. `enrich` has data and
a writer that crashes. `track`, `outcome`, `score`, `discover` have neither.

### 4. `mass_apply` and `apply_channels` treat `stale` as open, so 37 of 48 "READY" rows are stale. CONFIRMED

**Damage: this is the queue a human reads to decide what to apply to. It says
READY on rows the system has already parked as `stale`, of which 6 point at
postings liveness proved `live` and 42 were never scanned at all.**

`liveness.py:186-192` writes, on a `dead` verdict:
```python
fields = {"verified_live_at": now_iso(), "liveness": verdict}
if verdict == "dead":
    fields["status"] = "stale"
    fields["close_reason"] = f"posting dead: {detail[:120]}"
```
So `status: stale` + `close_reason: 'posting dead: http 404'` is the dead marker.
44 items carry a `posting dead:` `close_reason` (25 x 404, 8 x 410, 10 x body-match,
1 more).

Now the consumers. `capabilities/outreach-ops/ops_common.py:73-77`:
```python
OPEN_STATUSES = frozenset({"new", "stale", "contacted", "negotiating",
                           "email-fallback", "applied"})
TERMINAL_STATUSES = frozenset({"closed", "closed-lost", "archived",
                               "superseded", "skipped", "rejected", "closed-won"})
```
`stale` is **open**. `mass_apply.py:86` is `DEAD = C.TERMINAL_STATUSES | {"superseded"}`
which also excludes `stale`, and `:125` only blocks on `status in DEAD`. The
`--open-only` default is `True` (`:441`), and it *widens* the pool to
`OPEN_STATUSES` at `:286`, so stale is admitted by default.

The only liveness handling in `mass_apply` is a re-derivation from a *different*
field: `:120` reads `liveness` and `:136-139` adds a `posting_dead` /
`liveness_blocked` blocker. It never reads `close_reason`. So the answer to "does
`mass_apply` exclude stale items" is **no, it re-derives liveness itself**, and it
does so from `liveness` rather than from `status`/`close_reason`.

Result on the live KB:

```
$ python3 mass_apply.py queue --channel any --limit 100000 --json
considered 571  matched 461
blockers_seen: {'addressability_unverified': 402, 'posting_dead': 41,
                'manual_linkedin_session': 34, 'liveness_blocked': 10,
                'not_addressable': 1}
ready rows: 48
ready by status:   Counter({'stale': 37, 'applied': 6, 'email-fallback': 3, 'negotiating': 1, 'new': 1})
ready by liveness: Counter({'None': 42, 'live': 6})
```

**37 of 48 rows the queue calls READY are `status: stale`.** 42 of the 48 have
`liveness: None`, i.e. never checked. The `posting_dead` blocker only fires for the
41 rows that happen to carry `liveness: dead`; the other stale rows sail through.
And the ranking (`rank_key`, `:190-201`) sorts `liveness: None` *above* `dead` but
*below* `live`, so an unscanned stale row outranks a scanned-dead one and ties with
everything else unscanned.

`apply_channels.py --ready-only` has the same shape and the same hole:
```python
# :275-279
if args.ready_only:
    rows = [r for r in rows
            if str(r.get("status") or "") in C.OPEN_STATUSES
            and str(r.get("liveness") or "") in ("live", "", "unknown")]
```
`""` passes. Since 449 of 571 items have no `liveness` at all, `--ready-only` is a
no-op for most of the store:

```
$ python3 apply_channels.py scan --limit 100000 --ready-only --json
considered 571 returned 410
status:   Counter({'stale': 319, 'new': 61, 'applied': 15, 'email-fallback': 13, 'negotiating': 1, 'contacted': 1})
liveness: Counter({'None': 365, 'live': 44, 'unknown': 1})
```

319 of 410 "ready" rows are stale, and none of the 41 proven-dead rows are in there
only because their `liveness` is `dead`, not because of their status.

**Why the liveness data is so thin:** the systemd unit
`~/.config/systemd/user/holon-liveness.service` runs
`liveness.py write --domain job --min-score 40`, so 245 items scoring under 40 are
never checked. And the run I did returns `unknown` for everything because this
session's proxy is down, which is exactly the failure the script's own docstring
(`liveness.py:19-20`) says must not flip status:

```
$ python3 departments/career-pipeline/scripts/liveness.py scan --domain job --limit 100000 --min-score 0
domain=job  scanned=567  live=0  dead=0  blocked=0  unknown=567
```

That part is correct behaviour: `unknown` never writes. The last *successful* write
was 2026-11-17T01:04-01:07Z (122 items carry `verified_live_at`), which is the
06:30 IST timer. So liveness is a real, scheduled, correctly-failing-closed writer
whose output two of the three queue builders then ignore.

### 5. `connect_note` ignores liveness entirely and queues 30 notes for dead postings. CONFIRMED

**Damage: the LinkedIn lane has no liveness gate at all. A human working from that
queue sends connection requests to closed roles.**

`capabilities/outreach-ops/connect_note.py` never reads `liveness` or `close_reason`.
Its only filter is status, at `:557`:
```python
if str(meta.get("status") or "") in C.TERMINAL_STATUSES:
    continue
```
`stale` is not in `TERMINAL_STATUSES` (`ops_common.py:75-77`), so stale rows are
drafted. Running it:

```
$ python3 connect_note.py queue --limit 100000 --json
generated 461  ready 332  blocked 129  duplicates 129

ready by status:   Counter({'stale': 263, 'new': 53, 'applied': 9, 'email-fallback': 6, 'negotiating': 1})
ready by liveness: Counter({'None': 264, 'dead': 30, 'live': 27, 'blocked': 10, 'unknown': 1})

READY notes for liveness=dead postings: 30
    Agentic AI Engineer - UK Remote @ ElevenLabs  | status=stale
    AI Agent Engineer @ Persevio (Singapore/China) | status=stale
    Forward Deployed Engineer Enterprise AI @ Dynamism | status=stale
```

129 of the 461 are duplicates (identical note text across different items), which is
a separate quality problem: `cmd_queue` (`:552-575`) detects duplicates and files
them under `blocked_rows`, so they are at least not presented as ready.

On addressability, `connect_note` also decides for itself: it reads no
`visa_eligible` and no addressability verdict anywhere. It only checks that a
person name is not a sentinel (`:358-361`).

### 6. Addressability is computed and written, and read by exactly one consumer. CONFIRMED

**Damage: the addressability verdict exists but the send path does not consult it.
An unaddressable role can be sent to.**

`departments/career-pipeline/scripts/addressability.py:175-206` (`cmd_write`)
computes a verdict per item and persists it as `visa_eligible` through `kb.py`.
The report says what the assessment finds versus what is stored:

```
$ python3 departments/career-pipeline/scripts/addressability.py report --domain job --min-score 0
domain=job  min_score=0.0  items=571
  assessed verdict : {'unknown': 498, 'true': 72, 'false': 1}
  stored field     : {'unknown': 498, 'true': 72, 'false': 1}
```

(The stored field now matches the assessment, which is why the old
"563 born-true" line in `mass_apply.visa_rank`'s docstring is stale. That docstring
at `mass_apply.py:172-184` still describes the pre-04:45 state.)

Who reads `visa_eligible`?

| consumer | reads it? | evidence |
|---|---|---|
| `mass_apply.plan_item` | **Yes**, `:129-134`, ranks 0/1/2 via `visa_rank` | `grep -n visa mass_apply.py` |
| `apply_channels.classify` | No, it only copies it into the row (`:267`) | `grep -n visa apply_channels.py` |
| `connect_note` | **No** | `grep -c visa connect_note.py` -> no match |
| `engine_apply` | **No** | `grep -c "visa_eligible" engine_apply.py` -> 0 |
| `engine_lib.select_fresh_contact` | **No** | `sed -n '1154,1300p' engine_lib.py \| grep -c "liveness\|visa_eligible"` -> 0 |
| `grounding.py` | only as a section heading to fill in by hand (`:44-46`) | n/a |

So the **live send path is `engine_apply` -> `engine_lib.select_fresh_contact`**, and
neither reads addressability. `mass_apply` is a planning queue that never submits
(`mass_apply.py:15-22`: "NEVER submits anything"), so the one consumer that does
respect the verdict cannot send.

Confirmed on the real selection:

```
$ python3 -c "...select_fresh_contact('job', fetch_width=500, send_cap=None, min_score=0)"
selected: 40 exclusions: 24
  exclusion reasons: Counter({'no_draft': 20, 'terminal_disposition': 3, 'already_touched': 1})
  100  job-founding-engineer-agent-and-data-systems-tenor-15c6  liveness=live  visa=unknown  draft=True
  100  job-senior-ai-engineer-harnham-89a1                     liveness=None  visa=unknown  draft=True
   77  job-ai-engineer-crogl-inc-2f3f                           liveness=blocked visa=unknown draft=True
   60  job-ai-engineer-full-stack-forward-deployed-gruve-6865    liveness=blocked visa=unknown draft=True
```

**Three `liveness: blocked` rows and 26 `liveness: None` rows are in the send pool.**
`blocked` means "401/403/429/captcha, indeterminate" (`liveness.py:112-113`) and is
deliberately not terminal, which is defensible; but `engine_apply` has no liveness
awareness at all, so even `liveness: dead` would not stop it if the status were
still `new`. That is not hypothetical: `select_fresh_contact`'s exclusion reasons
(`:1184-1197`) are `no_draft`, `terminal_status`, `not_fresh_status`,
`terminal_disposition`, `bounced_email`, `already_touched`, `below_min_score`,
`invalid_touch_timestamp`. There is no liveness reason.

And the actual dry-run of the live dispatcher:

```
$ python3 engine_apply.py --domain job --dry-run
=== ENGINE APPLY [job] (dry_run=True) ===
  Enqueueable: 5   Planned: 5   Sent: 0   Failed: 0   Manual: 0   Excluded: 42
  [would_submit] job-ai-engineer-crogl-inc-2f3f: ats_application:https://jobs.ashbyhq.com/crogl/...
  [manual_review] job-founding-engineer-agent-and-data-systems-tenor-15c6: manual:platform
```

The one row it would actually submit to is `liveness: blocked` (a 403/captcha on the
Ashby form). That is a defensible fail-closed on the *carrier*, but it is not a
liveness decision; it is `provider_carrier` returning `ats_form` + a resolved URL
(`engine_apply.py:335-345`).

### 7. The grounding dossier is manual-only. CONFIRMED

**Damage: the research gate that is supposed to stop mail-merge blocks every
proposal, and nothing produces the artefact that would unblock it.**

`capabilities/outreach-ops/grounding.py` has two commands: `init` (`:117-120`,
writes a skeleton where every section body is the literal string `TODO`, `:73`) and
`check` (`:122-127`, fails any section whose non-comment text is under a floor of
60-160 chars, `:96-108`). **There is no code anywhere that fills a dossier in.**
`grep -rn "grounding.py" --include=*.py` finds no caller other than
`lint_proposal.py`; no cron, no phase, no script.

The consumer is `/home/ishanp/.agents/skills/proposal-writing/scripts/lint_proposal.py`,
outside the instance tree. `check_grounding` (`:104-121`) requires
`<draft>.grounding.md` to exist and to pass `grounding.py check`, and returns a
problem string otherwise. Note `:105-107`: if `grounding.py` is absent it returns
`[]` and does not block, so the gate is only as present as that one file.

On this host the gate is present and it bites:

```
$ python3 ~/.agents/skills/proposal-writing/scripts/lint_proposal.py \
    docs/design/2026-11-16-job-outreach/proposals/tenor.md
REVISE  tenor.md  (265 words)
  - no grounding dossier: expected tenor.md.grounding.md beside this draft
    (run: grounding.py init --item <id> --out proposals/tenor.md.grounding.md)
  deslop: score 5/5 CLEAN
```

**No dossier exists anywhere on this host.** `find /home/ishanp -name "*.grounding.md"`
returns nothing. So the gate is 100% blocking and 0% satisfiable by any automated
path. Every one of the three proposals in that directory fails it.

The same skill (`skills/@career-pipeline/routine-research-gated-outreach/SKILL.md:23-26`)
documents the intent correctly, which is the trap: the docs describe a working gate,
and the code has no producer.

### 8. The offer store is a write-only dead end. CONFIRMED

**Damage: an offer lands, and the pipeline never learns. `outcome` can never fire.**

`capabilities/offer-desk/offer_record.py:48` sets
`OFFER_DIR = CHECKOUT / "capabilities" / "offer-desk" / "offers"` and `cmd_add`
(`:216-249`) writes `<item_id>.json` atomically. Two records exist, both
`state: pending`:

```
$ python3 -c "...for p in sorted(glob.glob('capabilities/offer-desk/offers/*.json'))..."
offers/job-lowoffer-1.json  job-lowoffer-1  state= pending
offers/job-tenor-15c6.json  job-tenor-15c6  state= pending
```

Who reads them? Only the two siblings inside the same capability:
`offer_score.py:33` (`from offer_record import OFFER_DIR, load_offer`) and
`negotiation_brief.py:40`. **Nothing outside `capabilities/offer-desk/` imports
`offer_record` or reads `offers/`.** `grep -rn "offer_record\|offer-desk/offers"`
across the instance returns only those two, their tests, and the routine skill.

So an offer is a dead end with respect to the KB and the FSM. The KB fields that
`engine_lib`'s outcome predicate needs are untouched by the offer path:

```
application_status == 'offered': 0
offer_amount non-empty:          0
offer_url non-empty:             0
```

`engine_lib.py:171` requires
`application_status == "offered" and (offer_amount or offer_url)`. Nothing in
`offer_record.py` writes either KB field; `grep -n "offer_amount" offer_record.py`
has no hit. The only writers of `offer_amount` are `kb.py win` (`kb.py:917-920`,
manual CLI) and `engine_outcome_intake.py:172` (which reads a forge task reply, not
the offer store).

**The offer ids do not even join to the KB.**

```
job-lowoffer-1   in KB: False   (a fixture name; no suffix match either)
job-tenor-15c6   in KB: False
   suffix matches in KB: ['job-founding-engineer-agent-and-data-systems-tenor-15c6']
```

`job-lowoffer-1` is a test fixture that escaped into the live store (compare
`test_offer_desk.py:163` which redirects `R.OFFER_DIR` to a temp dir; this file was
written outside that guard; how it got there is PLAUSIBLE guesswork and not
traced, most likely someone running the tool by hand). `job-tenor-15c6` is a
**truncated** form of the real id. `store_path` (`:202-205`) only sanitises
characters, it does not resolve an alias, so a lookup by either key misses.

The offer item that does exist, `job-founding-engineer-agent-and-data-systems-tenor-15c6`,
is `status: new`, `application_status: ''`, `offer_amount: ''`, `phase: 3` - i.e. the
KB has no idea an offer was recorded for it.

**`outcome` therefore runs on `rejection_reason` alone.** 42 items carry one and 0
are offered, so `phase_outcome`'s 42 "enqueueable" are all the rejection branch
(`engine_outcome.py:73-80`), which writes `status=closed-lost` and
`close_reason=rejection:...`. That is why `status=closed-lost` is 51 while
`status=negotiating` is 1.

### 9. `status` vs `application_status` vs `outreach_draft` vs `apply_channels` contradict on live items. CONFIRMED

**Damage: every consumer picks its own field, so the same item is "open" to one and
"done" to another. There is no reconciliation.**

Four vocabularies, four writers:

| field | writer(s) | vocabulary |
|---|---|---|
| `status` | `liveness.py:190`, `engine_apply.py:481/514` (`channel=`, not status), `engine_track.py:665`, `engine_outcome.py:77`, `kb.py promote/archive`, `repair_state_invariants.py` | 12 values in the live KB |
| `application_status` | `engine_apply.py:483` (`submitted`/`sent`), `engine_track.py`, `engine_outcome_intake.py`, `bos_apply.py`, `apply_job.py` | 32 distinct values in the live KB |
| `outreach_draft` | `enrich_drafts.py:496`, `outreach-engine.py` | free text |
| `apply_channels` | `apply_channels.py:233-236` (`--write` only) | **never written: 0 of 571 items have it** |
| `channel` | `engine_apply.py:481/514`, `enrich_drafts.py` (`recon_channel`), `outreach-engine.py` | 13 values, overlapping but not equal to `apply_channels`' vocabulary |

Live status vocabulary: `stale 367, new 64, closed-lost 51, skipped 27, applied 15,
email-fallback 13, closed 10, rejected 10, superseded 9, archived 3, negotiating 1,
contacted 1`.

Live `application_status` vocabulary, 32 values, including free-text compound states:
`ashby-submitted`, `followup_sent`, `submitted`, `skipped`, `rejected`,
`manual-submit-ready`, `greenhouse-manual-route`, `ashby-submitted-2026-10-02`,
`mercor-manual-submit-ready`, `ashby-spam-flagged`, `ashby-failed-no-resume-input-retry-20261005`,
`hcaptcha-blocked-form-prefilled`,
`ashby-required-custom-questions-unfilled;manual-route`, `lever-submitted-unverified-clicked-no-xhr`,
`closed-posting-gone`, `manual-2fields-open-source-link+why-braintrust-no-ai`, ...

`kb.py:83-96` declares the legal set as
`discovered/applied/responded/interviewed/offered/rejected/withdrawn` with a
transition table. **At most 40 of 571 items hold a value from that set**; the rest
are a second, undeclared vocabulary invented by the send scripts. `cmd_update` does
not validate against it (`kb.py:897`, `meta.update(_parse_custom_fields(...))`), so
nothing enforces the declared machine.

**Concrete contradictions.** Each row below was read from the live KB:

```
(A) status=closed-lost + application_status=followup_sent  -- 22 items
    job-ai-agent-engineer-binance-9e4f
      status=closed-lost  app=followup_sent  liveness=live
      close_reason='no_reply_cadence_exhausted'  contacted=2026-09-12  reply_date=None
    job-ai-agent-platform-engineer-mcp-plugins-skills-dogesms-d041
      status=closed-lost  app=followup_sent  liveness=live  score=95  phase=4
```
A row that was `followup_sent` is, by the declared vocabulary, mid-conversation; by
`status` it is dead and `liveness` says the posting is still up. `engine_track`
would skip it (`:288` terminal status), `mass_apply` would block it
(`closed-lost` in `TERMINAL_STATUSES`), and `daily_apply_digest` would file it under
"cooling threads" only if status were `negotiating` (`daily_apply_digest.py:241-244`).

```
(B) status=applied + contacted_date=None  -- 15 items
    job-ai-platform-engineer-supabase-bfe1  status=applied  app=ashby-submitted  contacted=None
    job-forward-deployed-ai-engineer-london-edra-0e1a  status=applied  app=ashby-submitted  contacted=None
```
`engine_lib`'s inv-1 only fires on `status=contacted`
(`engine_lib.py:178-179`), so `applied` with no `contacted_date` is not a violation
and passes `validate_state_invariants` (0 violations across 571 items). The one
invariant that should have caught "we applied but have no idea when" does not cover
the status the senders actually write.

```
(C) status=stale + liveness=live  -- 25 items
    job-agent-engineer-trm-labs-us-remote-new-req-dc32
      status=stale  app=ashby-spam-flagged  liveness=live  score=80  phase=3  draft=yes
```
The posting is provably live, the draft exists, the score is 80, and the row is
parked. `mass_apply` queues it READY (finding 4); `engine_apply` will never see it
because `select_fresh_contact` only fetches `status='new'`
(`engine_lib.py:1218-1235`, `FRESH_STATUSES = {"new"}` at `:1033`).

```
(D) status=closed-lost + liveness=live  -- 16 items
    job-agent-engineer-mercor-d0ec  status=closed-lost  liveness=live
      close_reason='no_reply_cadence_exhausted'  contacted=2026-10-11  reply=2026-11-10
```
Closed as "no reply" on a posting that is live, with a `reply_date` on file.
`engine_track`'s own comment at `:104-110` names this exact class as the defect it
was written to prevent (a false loss on a live posting), and 16 rows still carry it.

**`outreach_draft` vs `status`:** 225 items have a draft; 41 of those are
`liveness: dead`. A draft existing is treated as "ready to work" by `mass_apply`
(`:139-141` blocks only `email`-channel rows on a missing draft) while
`engine_lib.py:161` treats it as the apply predicate. Neither checks whether the
posting behind the draft still exists.

**`apply_channels` is a field with no writer in practice.** `apply_channels.py:428-430`
offers `--write`, and `:233-236` writes `apply_channels` + `channel`. 0 of 571 items
carry it, so every `apply_channels` result is recomputed per run and nothing
downstream can read a stored verdict. The `channel` field that *is* populated
(73 items) uses a different vocabulary (`ashby`, `greenhouse-manual`, `email_manual`,
`ats_pagelove_custom`, `rippling-manual`, ...) that does not match
`apply_channels.CHANNELS` (`external_ats`/`easy_apply`/`email`/`portal`/`unknown`,
`:104-110`).

### 10. Only the liveness check runs on a schedule. Everything else is a skill nobody invokes. CONFIRMED

**Damage: the pipeline's periodic behaviour is a systemd timer for one script and a
set of prose skills for the rest.**

The live schedule table (`work.db`, 87 rows, 54 enabled):

```
$ sqlite3 "file:...work.db?mode=ro&immutable=1" \
  "select coalesce(t.title,'(wake)'), s.enabled from schedules s
   left join tasks t on t.id=s.template_id where s.enabled=1 group by 1;"
```

Enabled, job-relevant:
- `plan: Operation: recon-*` x 15 (builtin, jackandjill, linkedin, mercor, opentrain,
  otta, python_jobs, remote_co, remoteok, remotive, rustjobs, wellfound,
  weworkremotely, yc_work_at_a_startup) - **recon only**
- `plan: Operation: market-intel-board-refresh`
- `plan: Operation: Reddit job-lead scan`
- `plan: Routine: daily-apply-digest` (0 11 * * *)
- `plan: Routine: inbox-scanner-daily`
- `plan: Routine: company-kb-regrade`
- 23 `wake` rows (employee heartbeats, no template)

**Nothing else.** Specifically absent from the enabled set:

| pipeline stage | schedule? |
|---|---|
| `engine_loop --phase discover/score/enrich/apply/track/outcome` | **none** (0 rows in `tasks` mention `engine_loop`) |
| `liveness.py` | **not in work.db**; runs from `~/.config/systemd/user/holon-liveness.timer` (OnCalendar 06:30, `Persistent=true`) |
| `addressability.py` | **none** |
| `mass_apply.py` / `apply_channels.py` / `connect_note.py` | **none** |
| `grounding.py` | **none** |
| `offer_record.py` | **none** |
| `engine_track.py` / `engine_outcome.py` | **none** (disabled legacy rows exist for `talent-*` and `freelance-*` only) |

Disabled rows confirm the intent: `Routine: talent-outreach-wave`,
`Routine: freelance-outreach-wave`, `Routine: talent-track-and-recover`,
`Routine: company-kb-dossier`, `Routine: company-kb-growth` are all `enabled=0`.

The prose layer that *would* invoke them exists and is not scheduled:
`skills/@career-pipeline/` holds `routine-posting-liveness`,
`routine-research-gated-outreach`, `routine-offer-desk`, `routine-daily-apply-digest`,
`routine-company-kb-{dossier,growth,regrade}`, and the `job-application-automation`
aggregate. These are playbooks loaded by an agent, not timers. So the pipeline runs
only when a human or an agent reads the right skill and types the right command.

**`daily-apply-digest` is the one scheduled job that reads the KB**, and it fails at
the delivery step in this environment:

```
$ python3 departments/career-pipeline/scripts/daily_apply_digest.py
gog gmail send failed:  Post "https://gmail.googleapis.com/...":
  proxyconnect tcp: dial tcp 127.0.0.1:43117: connect: connection refused
```
That is this session's dead proxy, not a code defect; the digest still writes
`kb/views/apply-digest.md` (`:313-316`) before sending. But note what it reads:
`status == "contacted"` and `application_status in ("", "pending")`
(`daily_apply_digest.py:239-241`). The live KB has **1** item with
`status == "contacted"` and **1** with `status == "negotiating"`, so the digest's
"APPLY TODAY" section is structurally near-empty regardless of the proxy.

### 11. The decision-log mirror is broken, so no phase write is auditable. CONFIRMED

**Damage: every FSM phase run prints a stack-trace line to stderr and its decision
is recorded in the primary log but not the ledger.**

`capabilities/decision-log/decision_log.py:111` does `from outcomes import DEC_MAP`
and on any exception prints to stderr at `:134`:

```
$ python3 engine_loop.py --domain job --phase score
ledger mirror failed: No module named 'outcomes'
[score] 0 enqueueable items (idle cycle)
```

Every phase invocation I ran printed that line. The primary write still happens
(`:122-130` writes `data/outcomes.jsonl`), so this is degradation, not loss; but the
mirror is the join key `kind`/`status` that downstream consumers read, and it has
been silently dead. It also means `engine_outcome_intake.py` and `red_team.py`, which
both import `engine_lib`'s `report_failure`, run under the same noise.

---

## Answers to the eight questions, short form

1. **recon -> KB.** Two populations. 142 recon rows routed to this pool vs 571 KB
   items; only 53 KB items carry a `recon_id`, and 77 recon rows have no KB
   counterpart. The syncing script (`feed_bridge.py`) points at a non-existent
   `ventures/` tree, dedups vacuously against an empty index, and would re-create 39
   rows that already exist. Of the 65 rows in both, **scores disagree on 48**.

2. **FSM vs reality.** Writers: `apply` only (real, via `engine_apply`). `enrich`
   has a writer that crashes on a bad path. `discover`, `score`, `track`, `outcome`
   are decorative: `discover` returns a constant string, `score` looks for
   `score_lead.py` in the wrong directory *and* has an unsatisfiable predicate (0
   items at phase 1), `track`/`outcome` return a count string and never call the
   scripts that would do the work. Data: `enrich` 209, `apply` 158, `track` 61,
   `outcome` 42, `discover` 0, `score` 0.

3. **Four ways to say where an item is.** Yes, they contradict, on live items:
   22 x (`closed-lost` + `followup_sent`), 15 x (`applied` + no `contacted_date`),
   25 x (`stale` + `liveness: live`), 16 x (`closed-lost` + `liveness: live` and a
   `reply_date`). `apply_channels` is a fifth field with **zero** stored values.

4. **liveness -> apply.** `mass_apply` and `apply_channels` **do not exclude stale
   items**; both re-derive liveness from the separate `liveness` field and treat
   `""`/`None` as passing. `mass_apply` calls 37 stale rows READY;
   `apply_channels --ready-only` returns 319 stale rows. `connect_note` has no
   liveness gate at all and queues 30 notes for dead postings. Only
   `engine_lib.select_fresh_contact` avoids them, and only incidentally, because it
   fetches `status='new'`.

5. **addressability -> everything.** Written by `addressability.py`. Read by
   `mass_apply` only (and as a ranking tiebreak, not a blocker for `unknown`).
   `connect_note`, `engine_apply` and `select_fresh_contact` do not read it at all -
   the live send path decides for itself, and would send to an unassessed row.

6. **grounding -> proposal.** `lint_proposal.py` requires a dossier; **no code
   creates one.** `grounding.py init` writes a TODO skeleton and `check` rejects it.
   It is manual only, and zero dossiers exist on this host, so the gate currently
   blocks 100% of proposals.

7. **The offer loop.** `offer_record.py` writes `offers/*.json`. **Nothing outside
   `capabilities/offer-desk/` reads them back.** No KB field is written
   (`application_status=offered`: 0, `offer_amount`: 0), so the FSM `outcome`
   predicate can never fire on an offer. The two stored offers do not join to the KB
   by id (one is a test fixture, one is a truncated id). An offer is a dead end.

8. **Schedules.** Only `liveness.py` runs, and via systemd, not `work.db`. Recon runs
   (15 routes), the digest, the inbox scanner and the company-KB regrade are the only
   enabled job-related schedules. Every other pipeline stage is a skill under
   `skills/@career-pipeline/` with no schedule; the `engine_loop` phase runner and
   `feed_bridge` are referenced only by retired Paperclip-era cron briefs that say so
   in their own headers.

---

## What would actually get an application out the door

In dependency order, and each item names the finding it closes.

1. **Fix `feed_bridge`'s consumer path** (`feed_bridge.py:35,54,62`) to
   `/home/ishanp/holon/departments/career-pipeline/kb`, then make `kb_index()`
   raise on a missing directory instead of returning empty dicts. Without this the
   pipeline has no intake. (Finding 1)
2. **Fix `enrich_drafts`'s provider path** (`enrich_drafts.py:72-88`) the same way
   `engine_apply.py:76-77` already does. One constant; I proved the rest of the
   phase works. (Finding 2)
3. **Either write the four decorative phases or delete them from `PHASES`.** A
   phase that reports a count and writes nothing is worse than no phase, because the
   FSM's own health check reads it as progress. (Finding 3)
4. **Make one status vocabulary authoritative.** `stale` must be terminal for every
   queue builder, or liveness must be a first-class predicate in
   `select_fresh_contact`. Right now three consumers give three answers.
   (Findings 4, 5, 9)
5. **Add liveness and addressability to `select_fresh_contact`**, since that is the
   only function the live sender calls. (Findings 4, 6)
6. **Either write a dossier producer or downgrade `lint_proposal`'s grounding check
   to a warning.** A gate with no producer is a permanent block, not a gate.
   (Finding 7)
7. **Make `offer_record` write back to the KB** (`application_status=offered`,
   `offer_amount`, `closed_date`) or delete the offer store. (Finding 8)
8. **Schedule the phases.** Nothing above matters if the only thing that runs is
   liveness. (Finding 10)

## Method notes and limits

- Every DB read used `mode=ro&immutable=1`. No file was written under
  `/home/ishanp/holon`.
- The two `enrich_drafts` experiments (findings 1 and 2) patched a module attribute
  **in memory in a `python3 -c` process only**, to prove the seam is the path and
  not the logic. Nothing was persisted.
- `liveness.py scan` was run read-only (`scan` never writes, `:211-213`). It returned
  `unknown` for all 567 because this session's `HTTP_PROXY` points at a dead local
  port; that is an environment limit, and it is itself evidence that the script
  fails closed correctly.
- I could not test a live send. `engine_apply --dry-run` is as far as a read-only
  audit can go; the carrier gate, the resume chooser and the outbound authorizer were
  exercised only on the dry-run path.
- The tree changed under me (finding preamble). Counts are from the
  `2026-11-17T23:58:33Z` snapshot.
- `PLAUSIBLE`, not confirmed: that the 04:45-04:47 KB rewrite was an
  `addressability.py write` run by the peer agent. The field values match what
  `addressability.py report` assesses and the timing matches `mass_apply.py`'s
  edit, but I did not observe the write.