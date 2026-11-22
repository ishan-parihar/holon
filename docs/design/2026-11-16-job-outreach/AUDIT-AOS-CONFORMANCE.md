# AUDIT: AOS conformance of the job-outreach capabilities

Date: 2026-11-18
Instance root: `/home/ishanp/holon`
Kernel source consulted for laws: `/home/ishanp/Documents/github/my-projects/holon` (`AGENTS.md`)
Scope: `capabilities/offer-desk/`, `capabilities/outreach-ops/`, and the scripts
`departments/career-pipeline/scripts/{liveness,addressability,outbound_gate,apply_job,bos_apply,inbox-scanner,followup-engine}.py`

Method. Every claim below is either a `file:line` cite, the output of a named command, or a test I
ran in this session. Where I could not verify, it is marked UNVERIFIED. Read-only throughout: no files
were changed, no schedule enabled, no service restarted. The only writes were temporary probe files,
all deleted (see §8).

Verdict in one line. The capabilities run: their offer store parses, their advice is computed and
their tests pass. But the capability LAYER cannot see any of it: the four new units are absent from
the registry, the staleness rule that should flag a never-synced manifest is structurally blind to
it, the two enabled career routines have failed every single run they were scheduled for since
2026-11-12 while their smokes are green, and one smoke names a file while guarding a different one.

---

## 1. Conformance matrix

Legend: **ok** present and correct · **weak** present but hollow · **wrong** present but incorrect ·
**absent** not present anywhere.

Columns: Bylaws unit (`bylaws/units/*.toml`, with `[[services]]`) · Smoke check (`holon.toml`
`[smoke.dept.career-pipeline]` / `[smoke.checks]`) · Schedule (`schedules` table, read-only) ·
Skill (`skills/@career-pipeline/<name>/SKILL.md`) · Test (`test_*.py` next to the code).

| Capability | Bylaws unit | Smoke | Schedule | Skill | Test |
|---|---|---|---|---|---|
| `capabilities/offer-desk/offer_record.py` | weak: unit exists on disk, **never synced**; file is mode 600 + ACL `---`, unreadable by the agent | weak `offer-desk-records` (holon.toml:181), real store-parse assertion | absent | ok `routine-offer-desk` | ok (33 tests, `test_offer_desk.py`) |
| `capabilities/offer-desk/offer_score.py` | weak: same unit, same 600 ACL | **wrong** `offer-desk-scores` (holon.toml:188): passes with `floor=None` (see 3.2) | absent | ok `routine-offer-desk` | ok (same suite) |
| `capabilities/offer-desk/negotiation_brief.py` | weak: same unit | **weak** `offer-desk-briefs` (holon.toml:195): proves only `mkdir` happened | absent | ok `routine-offer-desk` | **absent** (no test imports it) |
| `capabilities/outreach-ops/email_discovery.py` | weak: unit never synced, mode 654 (no exec bit for owner) | ok `outreach-email-discovery` (holon.toml:332), real offline assertions | absent | absent | ok (48 tests) |
| `capabilities/outreach-ops/apply_channels.py` | weak: same unit | ok `outreach-apply-channels` (holon.toml:339) | absent | absent | ok (21 tests) |
| `capabilities/outreach-ops/connect_note.py` | weak: same unit | ok `outreach-connect-note` (holon.toml:346) | absent | absent | ok (31 tests) |
| `capabilities/outreach-ops/mass_apply.py` | weak: same unit | ok `outreach-mass-apply` (holon.toml:353) | absent | absent | ok (32 tests) |
| `capabilities/outreach-ops/ops_common.py` | weak: same unit | ok `outreach-ops-common` (holon.toml:325), real KB round-trip | absent | absent | ok (14 tests) |
| `capabilities/outreach-ops/grounding.py` | **absent** (not in `outreach-ops.toml`'s five services, not in any unit) | **weak** `outreach-grounding-gate` (holon.toml:223): `--help >/dev/null && echo ok` | absent | ok `routine-research-gated-outreach` | **absent** |
| `scripts/liveness.py` | weak: `posting-liveness.toml` never synced, mode 600 + ACL `---` | **wrong** `liveness-classifies` (holon.toml:209): `test $? -le 1` accepts `unknown` (see 3.2) | absent in `schedules`; runs from `holon-liveness.timer`, which the OS cannot see (see §4) | ok `routine-posting-liveness` | **absent** |
| `scripts/addressability.py` | weak: `addressability.toml` never synced, mode 600 + ACL `---` | **wrong**/weak `addressability-classifies` (holon.toml:202): greps for `visa_eligible: false`, passes for a constant-false stub (see 3.2) | absent | **absent** | ok, but in another tree (`capabilities/offer-desk/test_offer_desk.py::CitizenshipTest`) |
| `scripts/outbound_gate.py` | **absent** | **wrong**: smoke tests the CRM canonical module, not this wrapper; wrapper ignores `--assert-closed` and exits 0 | absent | absent | ok (3 files, spied) |
| `scripts/apply_job.py` | **absent** (career-apply.toml declares `bos_apply.py` only) | **wrong/duplicated** `apply-job-ashby-import` (holon.toml:272) plus identical twin at :251 | absent in `schedules` (job-loop cron lanes are `cron-jobs/*.md`, not the table) | ok (2 skills) | ok (6 files) |
| `scripts/bos_apply.py` | ok: `career-apply.toml` (but **no health probe**) | **wrong** `apply-job-script-exists` (holon.toml:244) is `test -f`; plus byte-identical twins at :251 and :258 | absent in `schedules` | ok | ok (6 files) |
| `scripts/inbox-scanner.py` | weak: `inbox.toml` present but **no schedule of its own**; health is `--help >/dev/null` | **wrong** `scanner-active` (holon.toml:237) is `--help` reachability only, while the routine it guards has failed **24 of 24** runs (see 3.3) | freelance-agency's `inbox-scanner-daily` is enabled and runs the **freelance** copy, not this one | ok (`job-application-automation`) | **absent** |
| `scripts/followup-engine.py` | **absent** | **absent** | absent (`Routine: talent-followup-compound` present, enabled=0) | ok `routine-talent-followup-compound` | weak: 23 of 24 pass in `test_legacy_carrier_gate.py`, the gate-denial test fails |

Registry evidence for every "never synced" mark:

```
$ /home/ishanp/organism/mcp-venv/bin/python - <<'EOF'
import sqlite3
c = sqlite3.connect('file:/home/ishanp/holon/execution/runtime/work.db?mode=ro&immutable=1', uri=True)
db = {r[0] for r in c.execute("select slug from units")}
import glob, os
files = {os.path.basename(p)[:-5] for p in glob.glob('bylaws/units/*.toml')}
print("toml files:", len(files), "db rows:", len(db))
print("on disk but NOT in registry:", sorted(files - db))
EOF
toml files: 32 db rows: 28
on disk but NOT in registry: ['addressability', 'offer-desk', 'outreach-ops', 'posting-liveness']
```

And the registry was written once, 2026-11-15T07:41:48Z (`min/max(synced_at)` in `units`, n=28),
while the four manifests are dated 2026-11-16 12:00:39, 2026-11-16 12:02:22, 2026-11-16 12:04:05 and
2026-11-17 03:59:14 (`ls -la bylaws/units/`).

`holon cap graph` confirms the layer cannot see them: 28 units listed, no `offer-desk`, no
`outreach-ops`, no `addressability`, no `posting-liveness`; `holon cap fetch offer-desk` answers
`holon: ValueError: no unit 'offer-desk'`.

Why the staleness rule cannot see this: `holon/bylaws/units.py:268-273` computes
`if _synced_at(k, slug) and _synced_at(k, slug) < u["mtime"]`. For a slug with no row,
`_synced_at` returns `None`, the `and` short-circuits, and no problem is raised. A manifest that was
**never** synced is indistinguishable from a unit that was never declared. There is no rule, in
lint or in doctor, for "a manifest file exists with no row in `units`". That is the single highest
lever in this report.

`load()` parses the four (32 parsed, 0 problems) and `validate()` (lint) reports two `bind.service`
errors, both for the same root cause: `outreach-ops.toml:6` declares
`consumed = ["offer-desk", "identity"]`, bare unit names instead of `unit:service` refs. Every other
unit uses the namespaced form (`campaigns.toml:7`, `career-apply.toml:7`, `crm.toml:6`,
`outreach-mail.toml:6`, `strategy.toml:16`). The lint output:

```
ERRO bylaws.manifest  bylaws/units: outreach-ops.toml: consumes 'offer-desk', which no unit offers (bind.service)
ERRO bylaws.manifest  bylaws/units: outreach-ops.toml: consumes 'identity', which no unit offers (bind.service)
```

So the manifest that declares the whole outreach desk cannot be consumed by anything, and lint does
report it (2 of the 20 lint errors on the live instance are these two).

---

## 2. Orphans and near-orphans

Strict orphans (no unit, no smoke, no test, no skill): none of the seven scripts is a total orphan.
The OS is not blind to their existence; it is blind to their **health**. Ranked by how little of the
OS can see them:

**2.1 `departments/career-pipeline/scripts/followup-engine.py`.** No bylaws unit, no smoke check
(the only `followup` entries in `holon.toml` are entrypoints at :842-845 and :871-874, not checks),
and the one schedule that names it (`Routine: talent-followup-compound`) is `enabled=0`. It has a
skill (`routine-talent-followup-compound`). Its tests are in poor shape too:
`test_legacy_carrier_gate.py::test_denied_touch_asks_gate_for_exact_address_and_writes_nothing`
(line 344) fails, because the `_GateSpy` in that file does not accept the `record=` keyword the
production gate now passes; and `capabilities/infra/scripts/test_followup_veto.py` is never invoked
by any smoke and names a function (`_is_ishan_email`) that no longer exists in the module. So the
one test that would prove the gate refuses a send is broken, and the one that would prove the email
filter works references a deleted symbol.

**2.2 `capabilities/outreach-ops/grounding.py`.** No bylaws unit (the unit declares five services;
this is a sixth file, not declared), no test, a smoke that only runs `--help`. It is the enforcement
point of a Chair rule (skill `routine-research-gated-outreach`). The capability is real, tested
nowhere, and its only health signal proves argparse loads.

**2.3 `scripts/outbound_gate.py` (department wrapper).** No unit, no skill, no smoke of its own. The
one smoke that names `outbound_gate.py` (`crm-outbound-gate-closed`, holon.toml:733) resolves a
different file, `capabilities/crm/sub-systems/outreach/core/outbound_gate.py`, which is the canonical
module. The wrapper has no CLI at all: `python outbound_gate.py --assert-closed` prints the JSON state
and exits **0** regardless of whether the gate is open or closed, because `__main__` ignores argv
(`outbound_gate.py:220-222`). Measured: `rc=0`. The community-loo smoke works because it points at
the canonical module, not because gate assertion is understood. Any career-pipeline check copied from
that pattern would assert nothing.

**2.4 `scripts/addressability.py`.** No skill at all (a body reading the skill library is told
nothing about the gate; `skills/@career-pipeline/` contains no skill naming it). It has a unit, a
smoke, and tests, but the tests live in another tree (`capabilities/offer-desk/test_offer_desk.py`
`CitizenshipTest`, lines ~197-225), which is a surprising home and means a change to the classifier's
contract is validated in a file about offers.

**2.5 `scripts/apply_job.py`.** No unit. `career-apply.toml` declares `bos_apply.py` and mentions
`apply_job.py` nowhere. It is the file whose existence and identity two smoke checks disagree about
(§3.4). It is in `[dept.career-pipeline].undeclared` (holon.toml:817), so the department itself calls
it internal, while `apply-job-ashby-import` (holon.toml:272-276) insists it is the live ATS driver.

**2.6 `negotiation_brief.py`.** Declared, smoke-checked, skill-named, but **zero tests import it**.
The offer-desk suite (33 tests) covers `offer_record` and `offer_score` only.

**2.7 `scripts/inbox-scanner.py`** has a unit (`inbox.toml`), a smoke (`scanner-active`), and a skill
mention, but **no test and no effective smoke**, and the schedule that exists for an inbox scanner
(`inbox-scanner-daily`, 0 9,18 * * *) is owned by `freelance-agency` and runs the **freelance** copy
(`/home/ishanp/holon/departments/freelance-agency/scripts/inbox-scanner.py`, see the failing run
`run_01M7NAPQCEY6BWY3865G7VQT54/driver.log` line 1). The two copies differ by 114 lines
(`diff` of the two files, 114 output lines). The career copy has never been scheduled and its health
probe is `--help`.

---

## 3. False coverage

Two questions were asked. First, does the check pass as the agent user while failing as the operator,
or vice versa? Second, does any smoke assert on a real condition rather than reachability?

### 3.1 Run as the agent user

All 30 career-pipeline smoke checks were run **as** `holon-agent-01m4sf0wr27mgs9e1327aqxp1z`:

```
sudo -u holon-agent-01m4sf0wr27mgs9e1327aqxp1z env HOME=/home/ishanp \
  PATH=/home/ishanp/.local/bin:/home/ishanp/bin:/usr/local/bin:/usr/bin:/bin bash -c "<cmd>"
```

All 30 pass as the agent user, and all 30 passed as the operator. So the ACL defect that has burned
this project twice (files born with mask `---`, invisible to uid 956) did **not** void any of these
smokes today. Every target script and every capability file is readable by the agent
(per-file `test -r` probe, all 22 readable). The three career-pipeline smokes that hit the network
also pass as the agent.

Two caveats, both real:

- **As the operator, `liveness-classifies` takes a different path.** The operator shell carries
  `HTTPS_PROXY=http://127.0.0.1:43117`, which refuses every connection, so the liveness probe returns
  `verdict : unknown` with rc=0, and the smoke passes anyway (`test $? -le 1` accepts 0). The agent
  user gets `verdict : live http: 200`. The smoke cannot tell them apart, and it cannot fail on a
  blind classifier. See 3.2.
- **I was able to construct a determinate failure the check does not notice.** Against
  `https://httpbin.org/status/204...` the classifier answers `unknown` for `204` (body too short) and
  `dead` for `404`, both rc=0. All pass. That is the design intent ("only `dead` changes status"), but
  it means the smoke's green is not evidence the classifier can see anything.

The kernel's own recorded smoke results (`settings` table, key `smoke`, ts `2026-11-17T23:00:30Z`)
show all 30 career-pipeline checks `ok=True`, and they were run as the agent by the kernel itself
(`holon/execution/service.py:3699` runs each check as the agent user under isolation). So the OS has
been told, twice over, that the department is healthy. It is not: see 3.3.

### 3.2 Smokes that assert on reachability, not on the thing

Three career-pipeline checks are `--help >/dev/null` or `test -f`, proving only that the file parses
and exists:

| # | name | cmd shape | name claims |
|---|---|---|---|
| 1 | `cli-reachable` (critical) | `engine_lib.py --help > /dev/null` | engine_lib FSM importable |
| 13 | `scanner-active` | `inbox-scanner.py --help > /dev/null` | reply-capture path works |
| 11 | `outreach-grounding-gate` | `grounding.py check --help >/dev/null && echo ok` | the dossier gate must answer |
| 14 | `apply-job-script-exists` | `test -f .../bos_apply.py` | "apply-job" script exists (it tests bos_apply) |

(`cli-reachable` is critical. It is not false coverage in the dangerous direction, but it is a green
critical check that tests `--help` while the department's two enabled routines die.)

The rest of the field, judged by whether a check can distinguish the capability from a stub:

**`addressability-classifies` (holon.toml:202-206), wrong.** The command is
`... addressability.py check --text "US citizen/visa only" | grep -q 'visa_eligible: false'`. The
script exits **1** when the verdict is `false` (`addressability.py:172`), so the pipe's exit status is
grep's (0) and the smoke passes. Two consequences:

- The check asserts on stdout, not on the exit code the author chose for that verdict. If someone
  "fixes" the script's exit code to the usual `0 = ok` convention, the smoke still passes.
- A stub that always prints `visa_eligible: false` and exits 1 passes the smoke. Measured:

```
$ bash -c '/home/ishanp/organism/mcp-venv/bin/python /tmp/dsh-mut-7c/probe/addressability_always_false.py \
    check --text "US citizen/visa only" | grep -q "visa_eligible: false"'; echo $?
0
```

So the smoke cannot distinguish the real classifier from a constant `false`, which is the exact mirror
image of the defect it was built to prevent (a constant `true`). The check is critical=false and the
unit's own health line (`addressability.toml:25`) asserts `test $? -eq 1`, a different convention from
the smoke's `grep`, so the same property is pinned two different ways by two different authors.

**`liveness-classifies` (holon.toml:209-213), wrong.** The command is
`liveness.py check --url "https://example.com"; test $? -le 1`. The script exits `0` for every verdict
(`live`, `dead`, `blocked`, `unknown`) and `1` only when dead items are found in write mode, `2` on
usage/IO error. So `test $? -le 1` fails only on 2, and a classifier that answers `unknown` for every
URL passes forever. Measured: with the operator proxy refusing all connections, the probe prints
`verdict : unknown / URLError ... Connection refused` and exits 0. A stub that prints `unknown` and
exits 0 passes:

```
$ bash -c '/home/ishanp/organism/mcp-venv/bin/python /tmp/dsh-mut-7c/probe/liveness_stub.py \
    check --url "https://example.com"; test $? -le 1'; echo $?
verdict : unknown
detail  : mutated stub, no network attempted
exit=0
```

And the same check passes as the agent user, which takes the network path and gets `live`. The smoke
is not evidence that liveness works; it is evidence that the process does not crash.

The bylaws health for the same unit (`posting-liveness.toml:22`) is
`... liveness.py check --url https://example.com >/dev/null 2>&1; test $? -le 1'`, same shape.

**`outreach-grounding-gate` (holon.toml:223-227), weak, critical=false.** Literally
`grounding.py check --help >/dev/null && echo ok`. This is the `--help >/dev/null && echo ok` pattern
named in the brief. The real gate, `grounding.py check --out /tmp/nope.grounding.md`, exits 1 with
`THIN ... dossier does not exist`. The smoke would stay green if the gate were deleted and a stub
installed:

```
$ bash -c '/home/ishanp/organism/mcp-venv/bin/python /tmp/dsh-mut-7c/probe/grounding_stub.py check --help >/dev/null && echo ok'; echo $?
ok
exit=0
```

Reason given: "the Chair's rule is that no message is synthesised without a researched dossier". The
check proves `argparse` builds a help screen.

**`offer-desk-scores` (holon.toml:188-192), wrong.** `offer_score.py check` computes the compensation
block and returns 0 whenever `load_comp()` does not raise. An **empty** `compensation: {}` yields
`ok (floor=None target=None)` with rc=0, because the code only checks that the key exists and is a
dict (`offer_score.py:36-48`, and `cmd_check` never inspects the floor):

```
profile with `candidate: {compensation: {}}`  ->  ok (floor=None target=None)   rc=0
```

The smoke's reason is "without a floor every offer reads the same". The check passes precisely when
there is no floor. This is false coverage by construction, not a typo.

**`offer-desk-records` (holon.toml:181-185) is the opposite: a real check.** It parses every JSON in
the store and returns 1 on any unparseable file. Measured with a corrupted store:

```
$ python offer_record.py check; echo $?
unparseable offers: ['broken.json']   rc=1
```

It also creates the store directory as a side effect (`OFFER_DIR.mkdir(parents=True, exist_ok=True)`,
offer_record.py:280), which a pure health probe should not do, but it asserts a real condition.

**`offer-desk-briefs` (holon.toml:195-199), weak.** It mkdirs the briefs directory, counts `*.json`
in the offers dir and returns 0. It proves the interpreter runs and the directory exists. Reason:
"the negotiation brief builder must be runnable". It is not run.

**`offer-desk-tests` (holon.toml:216-220) and `outreach-ops-tests` (holon.toml:360-364) are real:**
both discover and run the real suites and grep for `^OK`. Offer-desk: 33 tests. Outreach-ops: 146
tests. Both exit 0 today.

**`outreach-ops-*` five unit checks are real, not help-shaped.** Each probes actual behaviour with
inputs and expected outputs (`email_discovery.py:857-938` matches a named address against a mailto
page and rejects junk; `apply_channels.py` pins `external_ats > email > easy_apply > portal > unknown`;
`connect_note.py:476-493` proves a 301-char note fails and a filler note fails while a specific note
passes; `mass_apply.py` pins dead/blocked/closed blockers). These are the strongest checks in the
suite.

### 3.3 The two enabled routines are dead and both smokes are green

This is the most important false-coverage finding in the report, and it is measured, not inferred.

`Routine: inbox-scanner-daily` (`tsk_01M5QXZ3GC4VNEX6B9SW8HPSA1`, enabled, `0 9,18 * * *`, owned by
**freelance-agency**). Every execute run has failed:

```
$ python - <<'EOF'
import sqlite3
c = sqlite3.connect('file:.../work.db?mode=ro&immutable=1', uri=True)
c.row_factory = sqlite3.Row
rows = list(c.execute("select t.created_at,t.status from tasks t where t.status='failed' "
                      "and t.stage='execute' and t.title like '%inbox-scanner-daily%' order by t.created_at"))
print(len(rows), rows[0]['created_at'][:16], rows[-1]['created_at'][:16])
done = list(c.execute("select count(*) from tasks where stage='execute' and status='done' "
                      "and title like '%inbox-scanner-daily%'"))
print("done execute runs:", done[0][0])
EOF
24 failed 2026-11-12T09:00 2026-11-17T18:01
done execute runs: 0
```

The run log (`execution/runtime/runs/run_01M7NAPQCEY6BWY3865G7VQT54/driver.log`) says:

```
$ /home/ishanp/organism/mcp-venv/bin/python /home/ishanp/holon/departments/freelance-agency/scripts/inbox-scanner.py
[exit] 1
ERROR: Token file not found: /var/lib/holon-agent-01m4sf0wr27mgs9e1327aqxp1z/.config/google_auth/tokens/ishan_dot_parihar_dot_official_at_gmail_dot_com.json
```

and `/var/lib/holon-agent-01m4sf0wr27mgs9e1327aqxp1z` is `drwx------` owned by the agent, unreadable
by the operator (`ls: cannot open directory ... Permission denied`), and the token file does not exist
(`ls: cannot access ... No such file or directory`).

The smoke that names inbox-scanner, `scanner-active`, runs `inbox-scanner.py --help` and passes
(rc=0). It is green. The capability has never succeeded once.

`Routine: daily-apply-digest` (`tsk_01M5QX2EAAVCMYP8M3QRHZVC6F`, enabled, `0 11 * * *`, career-pipeline).
Every execute run has failed:

```
12 failed 2026-11-12T11:00 2026-11-17T11:00
done execute runs: 0
```

The run log (`run_01M7MJPJF6X9HAHAJNCX7YBWCY/driver.log`) ends with:

```
FileNotFoundError: [Errno 2] No such file or directory: 'gog'
```

`gog` is `/home/ishanp/.local/bin/gog -> /home/ishanp/go/bin/gog`, and
`/home/ishanp/go` is not traversable by the agent (`drwx------`-equivalent: `ls: cannot open
directory '/home/ishanp/go': Permission denied`, and `command -v gog` as the agent returns rc=1).
`gog` is also absent from `[scope.dept.career-pipeline].commands` (holon.toml:146-148) and from
`[isolation] reads` (holon.toml:427), so the boundary fences off the one binary the routine needs.

The smoke that names the digest, `digest-forge-tag-live` (holon.toml:307-311), passes:

```
$ sudo -u holon-agent-01m4sf0wr27mgs9e1327aqxp1z ... python daily_apply_digest.py --check-forge-tag
ok: 3 task(s) on the board carry tag 'jobsearch'   rc=0
```

It green-lights the tag, not the digest. The digest has never been delivered once.

And the smoke that would catch a broken inbox scanner is green while the scanner fails every single
time with a missing credential, because the smoke never invokes the credential path.

### 3.4 The two apply-driver smokes contradict each other

`holon.toml:245-248` (`apply-job-script-exists`, the file exists gate):

```
reason = "ATS auto-apply driver (bos_apply.py; apply_job.py retired in 72ed8338f3); missing = no ATS submissions"
```

`holon.toml:272-276` (`apply-job-ashby-import`):

```
reason = "apply_job.py IS the live ATS driver for the job-loop p3/p4 cron lanes (... the 'apply_job.py retired'
note in the gate above is STALE). ..."
```

`holon.toml:251-255` and `holon.toml:258-262` (`apply-job-import-scripts` / `apply-job-import-job-engine`)
are byte-identical command strings (388 chars each, `IDENTICAL: True`), both importing `bos_apply.py`,
so `apply-job-import-job-engine` tests bos_apply.py, not the job engine. Neither check distinguishes
`apply_job.py` from `bos_apply.py` having broken, and one of the pair is redundant by construction.

Anyone reading the smoke names would conclude: is `apply_job.py` the driver or is `bos_apply.py`? The
two critical import checks are the same command, so the answer is whichever name you like.

### 3.5 Smoke checks that the department wanted, that are missing

- `followup-engine.py`: no smoke at all.
- `grounding.py`: no probe that the dossier gate actually refuses a missing dossier.
- `liveness.py`: no probe of `write` mode, the path the timer runs.
- `addressability.py`: no probe of `write` mode (the one that recomputes 563 `visa_eligible` fields).
- `negotiation_brief.py`: no test anywhere constructs a brief.
- The department has no "scripts compile" smoke (freelance-agency, architectural-leads and oss-growth
  each have one at holon.toml:376-389, :400, :476; career-pipeline does not).

### 3.6 ACL: the four new units and the skills library are unreadable by the agent

This is the same class of defect that has burned this project twice, in the new artifacts:

```
mode  ACL                                                       reach
600   offer-desk.toml      u:agent:rwx  mask:---   #effective:---   agent DENIED
644   outreach-ops.toml    u:agent:---  mask:r--                   agent DENIED
600   addressability.toml  u:agent:rwx  mask:---   #effective:---   agent DENIED
600   posting-liveness.toml u:agent:rwx mask:---   #effective:---   agent DENIED
```

And the skills tree:

```
skills/                     u:agent:r--  mask:r--   (no x)   agent cannot traverse
skills/@career-pipeline/    u:agent<UNSET>                   agent DENIED
skills/@career-pipeline/routine-offer-desk/SKILL.md   644   agent DENIED
```

The whole `skills/@career-pipeline/` tree (17 skills) is unreadable by the agent user. The only
reason a body can read a skill is the per-run export: the kernel writes resolved skills into
`execution/runtime/runs/<run_id>/skills/` (e.g.
`run_01M7MEDRNP07G7DA377GT7MMP0/skills/routine-offer-desk/SKILL.md`), and that directory is
`rwx` for the agent. So the delivery path works, but the library path, the one a body might try if
the run export were stale, is fenced. `holon.toml` itself and `work.db` are also unreadable
(`u:agent:---` / `u:agent:---`), which is by design for the store but means no agent can run the
`holon` CLI at all, let alone check its own capabilities.

Note: the agent user cannot even `ls /home/ishanp/holon` (rc=2, "Permission denied"), yet the capability
files are readable because they sit under an `--x` traverse on `capabilities/`. This is the exact
shape of the earlier incidents: a tree that is listable-but-unreadable for a parent and
untraversable for the child.

### 3.7 The mechanism, if you want to fix one line

The mode is what kills the ACL. Every file I created in a directory whose default ACL grants the
agent `rwx` is readable by the agent only when its mode's group bits are non-zero:

```
mode  agent reach   ACL mask
600   DENIED        ---
644   READABLE      r--
640   READABLE      r--
```

So a tool that writes with mode `600` (or a `umask` of `077`) inside this tree produces files that are
born unreadable to uid 956, no matter what the default ACL says. The three new unit manifests are
mode 600. That is the "already burned twice" mechanism, reproduced three more times on 2026-11-16.

---

## 4. Schedule gaps

What runs on a Holon schedule (the `schedules` table in `execution/runtime/work.db`, read-only):

| Schedule | cron | enabled | last run | Template |
|---|---|---|---|---|
| `Reddit job-lead scan` (career-pipeline) | `17 5 * * *` | yes | 2026-11-17T05:17 | `tsk_01M76WXFG1NQR3Y38SHVSXYDJ9` |
| `Routine: company-kb-regrade` | `40 7 * * *` | yes | 2026-11-17T07:41 | `tsk_01M5QXTGAV8V14YEZM1GRMZK9K` |
| `Routine: daily-apply-digest` | `0 11 * * *` | yes | 2026-11-17T11:00 (fails) | `tsk_01M5QX2EAAVCMYP8M3QRHZVC6F` |
| `Routine: inbox-scanner-daily` (freelance-agency) | `0 9,18 * * *` | yes | 2026-11-17T18:01 (fails) | `tsk_01M5QXZ3GC4VNEX6B9SW8HPSA1` |
| `Routine: talent-followup-compound` | `0 11,23 * * *` | **no** | never | `tsk_01M5QXTDVHFMZTQEPC49MZE6R0` |
| `Routine: talent-outreach-wave` | `0 1,5,9,13,17,21 * * *` | **no** | never | `tsk_01M5QX28RATKZS6FH3ZFG1ZJXY` |
| `Routine: talent-qualify-sweep` | `15 */4 * * *` | **no** | never | `tsk_01M5QX27WY25ZZP7ZXD1S6HW5P` |
| `Routine: talent-source-sweep` | `0 */4 * * *` | **no** | never | `tsk_01M5QX276HNZF17BQP1A84VS69` |
| `Routine: talent-track-and-recover` | `30 1,5,9,13,17,21 * * *` | **no** | never | `tsk_01M5QX29R1RWCVC17J6CB9RW8B` |
| `Routine: talent-weekly-retro` | `0 23 * * 0` | **no** | never | `tsk_01M5QX2BP04SK6RK57RX9SK8A2` |
| `Routine: talent-convert-desk` | `0 2,10,18 * * *` | **no** | never | `tsk_01M5QX2AGMZR8NCF5KF6590WKZ` |
| `Routine: company-kb-dossier` | `30 16 * * 2-6` | **no** | never | `tsk_01M5QX2CA27MNT3JFGH2HZJ2Q5` |
| `Routine: company-kb-growth` | `0 15 * * 1,4` | **no** | never | `tsk_01M5QX2D2GEEKPDGVF6YT2K3HQ` |

(`holon automation list` confirms all of the above, and confirms a `* * * * *` company-kb-regrade
row exists three times, all disabled.)

**Gaps.**

1. **offer-desk has no schedule.** No skill-run, no timer, no `schedules` row, no
   `adopted_automations` row. The skill is named `routine-offer-desk` and typed `playbook` with
   `version: 1` and `holon-native: true`, so it looks like a routine; nothing runs it. An offer that
   lands in `offers/` will sit until a human notices, which is exactly the failure mode the desk was
   built to fix.

2. **posting-liveness has no `schedules` row**, but it has a **systemd user timer**,
   `holon-liveness.timer` (enabled, active, `OnCalendar=*-*-* 06:30:00`, `Persistent=true`, last
   triggered 2026-11-17 06:34:48 IST, next 2026-11-18 06:33:48 IST). It is **not adopted**: it is
   not in `adopted_automations` (33 rows; `holon-tick.timer` is there at
   `adopted_automations` row `auto_01M7F1GW0RR90M3NR9579WHC2X`, `holon-liveness.timer` is not), so
   the OS cannot see it in `holon automation list`, cannot health-check it, and cannot notice if the
   timer is disabled. It is a routine that exists in systemd and not in the OS.
   The skill `routine-posting-liveness` says "Runs daily at 06:30 from `holon-liveness.timer`",
   which is a fact the OS cannot verify.

3. **research-gated-outreach has no schedule**, which is correct for a gate, but the skill is named
   `routine-research-gated-outreach` anyway.

4. **12 of the 14 career-pipeline `routine-*` skills are not on any enabled Holon schedule.** Two are
   enabled (`company-kb-regrade`, `daily-apply-digest`). `routine-posting-liveness` is the only one that
   actually runs, from the unadopted systemd timer above; the other 11 are disabled rows or have no row
   at all. So the OS's only enabled career routine delivers nothing and fails daily, and the routine that
   would keep the queue moving is not on any clock the OS knows about.

5. **`followup-engine.py` is manual-only** despite owning the cadence that stopped working (the one that
   would catch a dead posting, a dead mailbox, or a stale offer).

**Manual-only but named as routine:** `routine-offer-desk`, `routine-posting-liveness`,
`routine-research-gated-outreach`. (Also `routine-talent-*` x9 and `routine-company-kb-dossier/growth` x2,
all `enabled=0`.)

**Scheduled and enabled:** `Reddit job-lead scan`, `company-kb-regrade`, `daily-apply-digest`.
`inbox-scanner-daily` is enabled but belongs to freelance-agency and runs the freelance copy.

---

## 5. Convention drift

**HOLON_HOME.** Honoured (with a hardcoded default) by the new code:
`liveness.py:44`, `addressability.py:39`, `offer_record.py:47`, `offer_score.py:29`,
`negotiation_brief.py:37`, `ops_common.py:46`. Ignored by the pre-existing five:
`outbound_gate.py` (0 matches, hardcoded `/home/ishanp/holon/capabilities/crm` at :56), `apply_job.py`
(0 matches, 18 hardcoded `/home/ishanp` paths), `bos_apply.py` (0 matches, 4 hardcoded), `inbox-scanner.py`
(0 matches, `sys.path.insert` at :26 hardcodes `/home/ishanp/holon/capabilities/infra/scripts`),
`followup-engine.py` (0 matches, `sys.path.insert` at :49 hardcodes the same). So the new capability
roots are portable, the pre-existing scripts are not, and a different `HOLON_HOME` silently splits the
two.

One confusion: `apply_job.py:343-345` builds `Path.home() / "/home/ishanp/holon/..."`, which is
inert (an absolute second argument discards `Path.home()`), but it makes the reader believe a home
resolution is happening when none is.

**The `--json` flag.** House pattern is `--json` plus a subcommand. Present in outreach-ops
(`--json` on every subcommand) and honoured by `ops_common.py paths --json`. Absent in offer-desk
(0 occurrences of the flag; `offer_record show` prints JSON without a flag, `offer_score` prints text
with no way to get JSON), absent in `liveness.py` (it passes `--json` to `kb.py` internally but has no
own), absent in `addressability.py` (no `--json`), absent in `negotiation_brief.py`. `inbox-scanner.py`
has `--json` at :621. `followup-engine.py` has no `--json` of its own.

**Subcommand vs flag style.** House pattern is subcommand + `--json`. Offer-desk, outreach-ops,
liveness, addressability all use subcommands. The pre-existing five are flag-style with no
subcommands: `followup-engine.py` requires `--domain`, `inbox-scanner.py` is `--since/--max` flat,
`apply_job.py` / `bos_apply.py` are `--url/--dry-run` flat, and `outbound_gate.py` has **no CLI at
all** (module + a `__main__` that prints JSON and always exits 0, ignoring any argument).

**Duplicate and contradictory manifests.** `holon.toml.bak-classifier-20261117`,
`.bak-classifier-20261117T034814`, `.bak-outreach-20261117`, `.bak-smoke-20261116` all exist beside
`holon.toml`; the live file contains both "apply_job.py retired" (:247) and "the 'apply_job.py retired'
note in the gate above is STALE" (:275). The config carries both positions and neither is enforced.

**Skill kinds.** `routine-research-gated-outreach` is named `kind: playbook` with `version: 1` and
`holon-native: true`, so it is typed as an operational routine; it is a per-message protocol. The
`routine-*` prefix on 12 of 14 skills implies a cadence that does not exist (see §4).

**Test layout.** The new capability trees carry their tests beside the code
(`capabilities/outreach-ops/test_*.py`, `capabilities/offer-desk/test_offer_desk.py`) as the laws
require, discovered by both `unittest discover` and the smoke suite. The pre-existing five keep tests
under `departments/career-pipeline/tests/`, which is correct, but the suite is **red today**: 11 failed,
8 errors, 127 passed (`python -m pytest -q`). So for the pre-existing scripts the honest convention is
"a test file exists", not "the suite is green". `test_standalone_checks.py` fails on
`test_kb_update_archived.py` (`AttributeError: module 'kb_ish1842_cp' has no attribute '_RESIDENCE'`)
and on the score-lead and shortcircuit checks (`test_score_lead_spine_e.py` exits 1 with
`FileNotFoundError: '.../scripts/score_lead.py'`, and the real file is at
`capabilities/lead-score/score_lead.py`); `test_enrich_drafts.py` fails with `FileNotFoundError`
(5 failed, 1 passed, 8 errors);
`test_legacy_carrier_gate.py::test_denied_touch_asks_gate_for_exact_address_and_writes_nothing`
fails with `_GateSpy.__call__() got an unexpected keyword argument 'record'` (outbound_gate.py:184);
`test_source_attribution_wiring.py::test_the_operator_mapping_is_complete_in_both_places` fails.
None of these were caused by this audit.

**Cross-tree test.** `capabilities/offer-desk/test_offer_desk.py:17` inserts
`sys.path.insert(0, "/home/ishanp/holon/departments/career-pipeline/scripts")` and its
`CitizenshipTest` exercises `addressability.py`. A test in the offer-desk capability tests a department
script, so addressability has no test beside its own code and its coverage lives in another tree.

**ACLs as a convention.** The instance's default ACL for `$HOLON_HOME` grants the agent `---`
(`getfacl -p /home/ishanp/holon` shows `default:user:holon-agent-...:---`). Anything created directly
in that root is born unreadable to uid 956. New files created with mode `600` anywhere in the tree are
born unreadable too, regardless of the default ACL (measured: 600 → mask `---` → DENIED, 644 → mask
`r--` → READABLE). The capability and unit files this audit checked are a mixture of both shapes, so
there is no convention here at all: four manifests are 600, one is 644, eleven capability scripts are
654 (owner has **no** execute bit, though mode 654 gives group `r-x`), tell
`capabilities/outreach-ops/{apply_channels,connect_note,email_discovery,grounding,mass_apply,ops_common}.py`
are all mode 654 and none is executable by its owner, while `capabilities/offer-desk/*.py` are 751.
`capabilities/outreach-ops/` not being executable is harmless today (it is invoked via the interpreter)
but it means the tree's own `capability.undeclared` scan (shape 1: `bin/` only; shape 2: PATH symlinks;
shape 3: a department's `scripts/`) cannot see any of these files at all.

**`undeclared_capabilities` shape.** `_ENTRY_DIRS = ("bin", "scripts", "cron-jobs", "jobs",
"automations")` (`holon/bylaws/units.py:1077`), and shape 1 requires a `bin/` directory inside a
capability root. `capabilities/offer-desk/` and `capabilities/outreach-ops/` have no `bin/`, and they
are not `scripts/` at a department root. So **none of the 11 files in either capability tree can ever
be reported as `capability.undeclared`**, which is why `holon capability doctor` names none of them and
reports 23 career-pipeline scripts instead, all exempted by the `undeclared` list or declared as
entrypoints. The new capability is invisible to the one rule meant to notice an undeclared capability.

**Arg style / arity.** `ops_common.py paths --json` exists; offer-desk's `cmd_show` prints JSON
unconditionally; `addressability.py check --text` exits 1 on a false verdict (an inverted convention
for a "check" whose sibling `liveness.py check --url` exits 0 for every verdict). Two of the new
capabilities use `check` to mean "a health probe that exits nonzero when the world is wrong" and two
use it to mean "a one-off question that exits nonzero when the answer is no". The bylaws health lines
depend on which convention each file uses, and nothing binds them to one another.

---

## 6. Ranked findings

**Makes the OS blind (in order of blast radius):**

B1. The four new unit manifests exist on disk and are absent from the `units` table, so the kernel's
capability graph, `cap fetch`, `cap graph`, `cap audit` and the declared-reach calculus cannot see a
single one of them. The staleness lint (`units.py:269`) cannot fire because `_synced_at` is `None`
for a never-synced slug. Nothing in lint or doctor reports it.

B2. The staleness rule itself. A never-synced manifest is indistinguishable from an undeclared one, so
the one rule that would catch this class cannot. This is the smallest change with the largest effect:
make "manifest exists, no row" a finding.

B3. `skills/@career-pipeline/` is untraversable by the agent user (`skills/` is `r--` with mask `r--`,
no `x`), so all 17 skills are unreadable directly. The per-run export works around it, but the
instance's own skill library is not reachable from the environment the skills are written for.

B4. Four unit manifests are born unreadable to uid 956 (600 / `---`), one by explicit `---` ACL.
They upload fine for the operator and are invisible to the isolation boundary's target user.

B5. `holon-liveness.timer` is enabled and active but is not an `adopted_automations` row, so the
routine that keeps the queue free of dead postings runs on a clock the OS cannot observe, and
`holon automation list`, `automation.unseen` and the duplicate-automation check are all blind to it.

B6. `outreach-ops/grounding.py` is the enforcement point of the Chair's no-dossier-no-message rule and
no unit declares it, so no pooling department and no agent is offered it. The undeclared capability
scan cannot see it (B1's sibling: capability roots are scanned only for a `bin/`).

B7. `followup-engine.py`, `outbound_gate.py`, `apply_job.py` are unreachable from any bylaws unit, so
they are not capabilities the OS can offer, dispatch or revoke.

**Makes the OS lie (in order of how often it is read):**

L1. `inbox-scanner-daily` fails 24 of 24 runs with a missing credential; the smoke that names it
(`scanner-active`) is `--help` and green.

L2. `daily-apply-digest` fails 12 of 12 runs with `gog` absent/unreachable; `digest-forge-tag-live`
passes by asserting a tag count.

L3. `offer-desk-scores` passes with `floor=None target=None` (empty compensation block), which is the
precise failure its reason names.

L4. `liveness-classifies` passes for `unknown`, `dead`, and a network that is off, because
`test $? -le 1` accepts the verdict's exit code as unremarkable; a stub passes too.

L5. `addressability-classifies` cannot distinguish a real classifier from a constant `false`.

L6. `outreach-grounding-gate` is `check --help >/dev/null && echo ok`.

L7. `apply-job-import-scripts` and `apply-job-import-job-engine` are the same 388-character command
string under two names; `apply-job-script-exists` vs `apply-job-ashby-import` assert opposite things
about `apply_job.py`'s status, both critical in one file.

L8. `outreach-ops.toml` declares `consumed = ["offer-desk", "identity"]` in the wrong shape, producing
two lint errors, so the unit that would give the desk a closure (`cap fetch outreach-ops`) cannot be
built and lint is red for it.

L9. `offer-desk.toml:29` and `routine-offer-desk/SKILL.md` and `offer_score.py`'s docstring all still
describe the "$60k vs $130k" conflict, while the profile now carries $100,000 / $140,000 / $180,000
and the comments mark the $60k/$130k values as replaced (candidate-profile.yaml:268-307). The skill
instructs the agent to surface a conflict that no longer exists.

L10. `holon.toml` declares `apply_job.py retired in 72ed8338f3` at :247 and says that note is STALE at
:275. The registry cannot resolve the contradiction, and neither statement is enforced by any test.

**Cosmetic:**

C1. offer-desk prints no `--json` on any subcommand.
C2. `test_standalone_checks.py` failing (unrelated to this change) means the department suite is red,
which makes every "the tests pass" claim about the older scripts unfalsifiable in CI.
C3. `apply_job.py:343-345` builds `Path.home() / "/home/ishanp/holon/..."`, a no-op that reads like a
resolution.
C4. `holon.toml` carries three `.bak` copies of itself and a `.pre-d1.bak`.
C5. `outreach-ops` files are mode 654 (no owner execute bit) and ops_common prints a health banner
instead of a single verdict.
C6. `routine-*` kind is `playbook`, `version: 1`, undated, so skill freshness cannot be reasoned
about from the frontmatter.

---

## 7. What would fix it, in dependency order

1. Make lint report "a manifest exists with no row in `units`" (the B2 gap), then `holon bylaws sync`
   once, and confirm `cap graph` shows 32 units including the four. This also clears the two
   `bind.service` errors, because the four would then be in the table the check reads. (Read-only
   mode refused this audit, so the sync was NOT run.)
2. Fix `outreach-ops.toml:6` to namespaced refs (`offer-desk:offer-record`, `identity:candidate-profile`).
3. Re-check `holon lint --strict` and confirm the count of errors drops.
4. Decide the `apply_job.py` / `bos_apply.py` question; delete one smoke and rename the other.
5. Either grant `gog` to the career-pipeline scope or declare `daily-apply-digest` blocked; either add
   the Google token to the agent's reachable path or delete `inbox-scanner-daily` (or fix the credential)
   and make `scanner-active` assert on a condition that cannot be met by `--help`.
6. Adopt `holon-liveness.timer` into `adopted_automations`, or delete the timer and let the routine be a
   Holon schedule with a template, per the rest of the design.
7. Give `grounding.py` a service in `outreach-ops.toml` and a real check in the smoke suite.
8. Fix the mode on the four unit manifests to >= 644, and on `skills/` to grant the agent `x` on the
   directories (or concede the library is export-only).
9. `chmod u+x` the eleven `capabilities/outreach-ops/*.py` files (or accept that capability roots only
   see `bin/`).

I did none of these. This audit changed no files, no config, no schedule and no service.

---

## 8. Evidence and method notes

Everything in §1 and §2 comes from these read-only actions:

- `read` / `grep` on `holon.toml` (lines cited inline), `bylaws/units/*.toml`, capability and script
  sources, `skills/@career-pipeline/*/SKILL.md`, kernel source under
  `/home/ishanp/Documents/github/my-projects/holon` (`holon/bylaws/units.py`, `holon/execution/service.py`).
- `python -m pytest -q` in `departments/career-pipeline/tests` (127 passed, 11 failed, 8 errors).
- `python -m unittest discover -s .` in `capabilities/outreach-ops` (146 tests OK) and
  `python test_offer_desk.py` (33 tests OK).
- Read-only SQLite at `file:/home/ishanp/holon/execution/runtime/work.db?mode=ro&immutable=1` for
  `units`, `unit_services`, `schedules`, `tasks`, `runs`, `adopted_automations`, `settings`.
- `sudo -u holon-agent-01m4sf0wr27mgs9e1327aqxp1z env HOME=/home/ishanp ... bash -c <cmd>` for every
  smoke check and every ACL probe. All agent-run commands used the agent user, not the operator.
- ACL probes used temporary `.probe-*.tmp` / `.dsh-acl-probe.tmp` files and `.acl-probe.tmp`, all
  deleted afterwards (`rm -f` verified). `/tmp/dsh-smoke-1827/smoke.sh`,
  `/tmp/dsh-mut-7c/probe/*`, `/tmp/dsh-offer-probe-4a/` are scratch, still present under /tmp.
- I created and then removed `/home/ishanp/holon/docs/design/2026-11-16-job-outreach/.acl-probe.tmp`,
  and created and then removed `/home/ishanp/holon/docs/` and
  `/home/ishanp/holon/docs/design/2026-11-16-job-outreach/` because I had not verified the output
  path was the repo's. The report itself was written to the repo path.
- `holon capability doctor` and `holon lint --strict` were run read-only; the latter reports 20 errors.
- `holon bylaws sync` was **not** run (it writes), so B1 is unfixed.

Things I could not verify, stated plainly:

- Whether `holon bylaws sync` would actually repair B1 (it would, per `sync()` in `units.py:116-157`,
  but I did not run it).
- Whether the Google token file exists anywhere the agent can reach. It is under a `drwx------` tree I
  cannot read.
- Whether `gog` is reachable by the agent from any scope root. It is not reachable and it is not
  granted; I could not inspect the installer that produced the grant.
- The 2026-11-13 doctor run that named four failing career-pipeline checks
  (`run_01M7BFP95HKWGKHMBTWDXYPG7T`) predates fixes that landed since; I did not reconstruct which.
- `holon skill show` as the agent fails with `OperationalError: unable to open database file`, which
  is consistent with the agent not being able to open `work.db`; I did not confirm the intended
  design from the kernel docs.

Time spent: one session, read-only, 2026-11-17 evening to 2026-11-18 05:20 IST.
