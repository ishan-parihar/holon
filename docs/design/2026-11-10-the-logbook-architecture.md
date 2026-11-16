---
status: proposed
date: 2026-11-10
description: "Where the live Notion Logbook should live in holon: three options measured against the live data, the CONTRACT §9a seam, and the publication laws. The recommendation is a hybrid — the contract seam as the anchor, a sealed-filtered materializer in the instance tree, and the sidecar demoted to a bound tool. Ratification requested."
tags: [logbook, notion, architecture, capability, contract, privacy]
refines: 2026-10-17-kb-integration-design
---

# The Logbook's shape in the OS — a first-class capability, an instance-local store, or a sidecar

2026-11-10. The question this record answers: **where does the live Notion Logbook live in
holon?** Three shapes were on the table — (a) a first-class holon capability, (b) a
holon-home-local system agents operationalise themselves within, (c) a standalone git-tracked
private sidecar like `stage-diagnostics`. All three are evaluated here against measured
evidence, and a recommendation is put forward for the Chair to ratify.

**This record proposes; it does not build.** Nothing under `holon/` changed, no guard test is
owed, and no register row is closed. The three records that accompany it are the privacy
remediation (2026-11-10-the-sealed-rows-leave-the-publication-path.md) and the axis-ownership
consolidation (2026-11-10-one-owner-for-the-five-axes.md).

## 1. The shape of the thing being placed

Measured live against the Notion data source on 2026-11-10 (API version `2025-09-03`,
token read from the instance's own key file). Every figure below is a measurement, not an
estimate.

|Property|Value|
|---|---|
|Rows|7,984|
|Properties|23|
|Access unset|7,863|
|Access = Sealed|116|
|Access = Shared|5|
|Type totals|Activity 5,782 · Money 997 · Interaction 403 · Mind 378 · Diet 291 · System 122 · Work 10 · Body 1|
|Sealed by Type|Mind 110 · System 4 · Body 1 · Activity 1|
|Key|7,984 filled · 7,568 distinct · 34 duplicated keys covering 450 rows|
|Date|99.2% filled · 2022-08-30 → 2026-11-01|
|Name / Summary|99.5% / 99.2% filled · equal on 6,836 rows, divergent on 691 · 77 names over 400 characters, longest 1,872|
|Evidences (relation)|0 of 7,984 populated, on both sides of the relation|
|Area (relation)|67.0% filled, 12 distinct targets|
|Stream (relation)|0.3% filled, 12 distinct targets|
|Distilled Into (relation)|0 of 7,984 populated|
|ID (unique_id)|100% filled|
|Channel|**the property does not exist**|

Two of these facts shape every option that follows.

**The `Access` property is the privacy boundary, and it is 1.5% populated.** 116 rows carry
`Sealed`. The population is not scattered: 110 of the 116 are `Type = Mind`, and the
`mood-snapshot` family is **entirely** sealed — 96 sealed rows carry it in `Summary`, 110 carry
it in `Name`, and **no non-sealed row carries it anywhere**. A filter that is right for
psychological evidence and wrong by one row is not a filter; it is a hope.

**There is no `Channel` property.** CONTRACT §9a's `entries` schema names one
(`id, date, channel, title, body`), and the live data has nothing to fill it with. The
nearest candidate is `Type`, whose eight values the kernel would have to accept as a channel
vocabulary — which is a different thing from a channel, because the `Type` values are content
categories and a channel is provenance. This is the first place the contract and the data
disagree, and it recurs in every option.

## 2. What the kernel already has

CONTRACT §9a is a **dormant seam**, and it is the only place holon has ever reserved space for
this data. Measured, not inferred:

- `holon/core/paths.py` declares `logbook_db` at `capabilities/logbook/logbook.db`.
- `holon/capabilities/context.py` reads it with one fail-open SELECT: a bm25 top-5 over
  `entries_fts` joined to `entries`, selecting `date, channel, title, substr(body,1,400)`.
- `holon/integrity/lint.py`'s `pack_extstore` pins the column list against the code, so a
  schema change fails lint until CONTRACT §9a is version-bumped.
- `holon/integrity/doctor.py` checks a `meta` table carrying `api_version = "1"`
  (`EXTERNAL_STORE_VERSIONS = ("1",)`).

**The seam has never run.** On the live instance, `capabilities/logbook/` is empty and
`capabilities/logbook/logbook.db` does not exist. `capabilities/strategy/trajectory.db` does
not exist either. Both joins have therefore never been exercised against a real artifact,
which is precisely why R-6 contracted them while dormant rather than after a writer appeared.

### 2.1 A writer already exists — in the other stack

This is the finding that reframes the question. The B-side runtime already runs a Logbook
sync, against the **same** data source:

- `foundations/flight-ledger/core/sync.py` in the `organism` repository (a **private** remote).
- Driven by a systemd user timer, `logbook-sync.timer`, every 15 minutes.
- Its `data/notion.json` names the same `data_source_id` the measurement above used.
- Its `data/logbook.db` holds **7,984 rows** — every row, including **all 116 sealed ones**.
- Its `entries` table has `id, date, channel, title, body` (the CONTRACT §9a columns) plus
  `notion_id, entry_type, source, reason, last_edited_time, created_at, updated_at, meta,
  contact_ref`, and an `entries_fts` FTS5 table over `title, body` with external content —
  **the same shape the kernel's SELECT expects**.

Running holon's *own* `_logbook` SELECT against that database, read-only:

```
SELECT e.date, e.channel, e.title, substr(e.body,1,400) AS body
FROM entries_fts f JOIN entries e ON e.rowid=f.rowid
WHERE entries_fts MATCH ? ORDER BY bm25(entries_fts) LIMIT ?
```

returns five rows for the query `mood`. **All five are sealed.** A broader query
(`mood|sleep|journal|meal`) returns 12 sealed rows in its top 20.

The database carries **no access marker at all**: no `access` column, no `sealed` column, and
`meta` is empty on every row. A reader of that database cannot tell a sealed row from an
ordinary one.

This is not a leak today — the `.db` is untracked in a private repository. It is a **shape
that leaks the moment the seam is activated**, and it is the reason the seam must not be
activated before the access boundary is carried in the data.

The service is also currently **failing**: `logbook-sync.service` exits 1 with "No auth token
found for the current workspace", so the mirror is stale rather than live.

### 2.2 The precedent is already ruled

Holon's own corpus has ruled on this shape twice, and neither ruling was reversed:

- `docs/design/2026-10-17-kb-integration-design.md` classifies flight-ledger as
  **"bridge as-is"** — "the schema *is* the kernel's `capabilities/logbook` seam
  (column-compatible today)".
- `docs/design/2026-10-17-kb-architecture-audit.md` §2 R-6 **"the strategy/logbook seam:
  contract it while dormant"** — "document the two schemas as a versioned contract … so the
  day an external writer appears, drift cannot fail silently; add read commands only when
  one does."

And the open question was left open, explicitly, in
`docs/design/2026-10-17-organism-kb-capability-audit.md` §5, decision 3: *"The flight-ledger
bridge: stand up an A-instance logbook writer now, or leave the seam dormant under the
universal record's R-6 contract ruling."*

**This record answers that question.** The answer is: not yet, and not in the shape the data
currently has.

## 3. The three options, measured

### Option A — a first-class holon capability

A `holon logbook` command family, a genome blueprint, a materializer, an `Access` filter
enforced in the kernel, `capabilities/logbook/` in the backup tree, and the seam activated.

**For.** The seam already exists and is already contracted. The kernel's context bundle is the
natural consumer of 7,984 human-evidence rows, and today the bundle has no access to them at
all. A capability is the only option that makes the access boundary enforceable *in the
kernel*, which is the only place it can be enforced against an agent.

**Against, measured.** The cost is real and lands in the universal distribution:

- The universal repo is **public** (`ishan-parihar/holon`, `visibility: PUBLIC`). Any content
  rule, filter or row text shipped there is published.
- The scrub pack **does not protect it**. `is_overlay()` returns `True` on a checkout of
  `origin/main` itself, because `PERSONAL.md` and `scripts/sync-public.sh` are committed
  there. A host path in `docs/design/` therefore produces a *warning*, not an error, and
  `lint --strict` exits 0. `PERSONAL.md` states the law plainly: the scrub law "was **never a
  publish gate**".
- There is **no UUID rule**. A data-source id and a sealed row's text produce no finding at
  all. The scrub pack's content rules cover a home path, a bot-token shape, and a chat id;
  nothing else.
- `holon/integrity/backup.py`'s `TREES` is `("config", "skills", "bylaws", "adapters", "kb")`
  with `work.db` and `memory.db` copied explicitly. **`capabilities/` is not carried**, so a
  materialised `capabilities/logbook/logbook.db` would not be backed up until that tuple
  changes.
- `BLUEPRINTS` in `holon/vendor/genome.py` is
  `("intersubjective", "literature-research", "mind-topology", "ontology", "venture-pipeline")`
  — **no logbook blueprint**. `PROFILES` is empty.
- `holon lint` has **no `_kernel` scan and no `Sealed` check**. A capability that reads
  sealed rows is not caught by any existing gate.

**Verdict.** Correct long-term destination, wrong first move. A first-class capability
without an access filter is a sealed-content pipeline with a nice command name.

### Option B — a holon-home-local system

The Logbook lives in `$HOLON_HOME` as instance state, agents operationalise it themselves, and
the distribution ships only the mechanism to read it.

**For.** This is the option the architecture already points at. `AGENTS.md` says "this is the
kernel source, not an instance: no state lives here, and instances live at `$HOLON_HOME`".
The instance tree is **not a git repository** (measured: `git rev-parse` in the instance root
fails with "not a git repository"), and the distribution's `.gitignore` excludes `*.db`.
Instance facts are already routed to `$HOLON_HOME/config/operator-context.md` by role rather
than inlined. And the sidecar's own genome law reaches the same conclusion from the other
direction: `privacy = "local"` means "subjective data never leaves the machine", and
`holon/vendor/genome.py` **refuses** `privacy = "local"` on a repo with a git remote.

**Against.** Three real limits:

- **The kernel cannot enforce an access boundary it does not own.** If the store is local and
  an agent operationalises it, the `Access = Sealed` rule is a convention someone remembers,
  not a property the kernel checks. The measured leak in the sidecar is exactly this failure
  mode: no `Access` filter anywhere in `src/lens.py` or `scripts/notion_client.py`.
- The seam still has to be **activated** to be useful, and activating it is what §2.1 shows
  would pull sealed rows in.
- "Agents operationalise it themselves" needs a writer, a schema, and a gate, which is
  Option A's cost with Option B's weaker enforcement.

**Verdict.** The right *home*, and the right privacy posture, but it does not by itself answer
the question, because it does not say who writes, who reads, or what enforces `Sealed`.

### Option C — a standalone git-tracked private sidecar

The Logbook stays behind `stage-diagnostics`, which reads Notion directly.

**For, and this option is genuinely viable.** The sidecar is well-built for its actual job. It
has a `stage-diagnostics` blueprint, a `010-stage-diagnostics` kind file with four kinds
(`axis`, `reading`, `capacity-check`, `pathology-finding`), 23 capacity cells, and a test
suite. Its `docs/logbook-map.json` declares which Logbook `Type`s speak to which axis — a
declaration the operator can see and falsify, which is better than a per-row habit. Its
`logbook_evidence()` docstring names the honest finding that `Evidences` is populated on 0 rows
and that inventing links would be Goodhart by another name. It has **no git remote**, so
`privacy = "local"` is satisfiable. Its tracked files contain **none** of the sealed text
(measured: 0 of 116 sealed ids, 0 of 116 sealed texts across all 91 tracked files).

**Against, measured.**

- **The leak is total, not marginal.** `logbook_evidence()` selects by `Type` only. There is
  no `Access` filter anywhere in the sidecar. Live measurement of the emitted 2,400-character
  string: the psychological view selects 6,402 rows of which **111 are sealed** and emits
  **42 sealed texts**; the spiritual view selects 377 of which **110 are sealed** and emits
  **78 sealed texts**. The sidecar's own newest commits (2026-11-10) added a plan for the
  Logbook's filing loop and property schema and **still contain no `Access` or `Sealed`
  filter**.
- **The "2,500 rows" claim is wrong by 3.2×.** It appears in exactly two places, both the
  sidecar's own: its `stage-diagnostics/docs/design/2026-11-08-executing-the-remaining-gaps-2.md`
  (lines 5 and 120) and the `logbook_evidence()` docstring. That path lives in the sidecar's
  repository, not in this one. It appears nowhere in holon. The live count is 7,984.
- **Its `mood-snapshot` census is the `Summary` prefix census, and it is now 100% sealed.**
  The docstring cites `#` 272, `meal` 148, `journal` 118, `mood-snapshot` 93, `sleep-session`
  60. Measured live, those are exactly the `Summary`-prefix counts — and the 93
  `mood-snapshot` rows are **all 93 sealed**. The census that justified the feed as "raw
  first-person records" is, today, a census of the sealed population.
- **It has no route into holon.** `HOLON_LENS_CLI`, `lens_cli` and `[diagnostics]` appear
  **nowhere** in `holon/` or `docs/`. The sidecar's `scripts/holon_lens.py` reads only the
  `HOLON_LENS_CLI` environment variable and never `holon.toml`; its docstring advertises
  `[diagnostics] lens_cli` in `holon.toml`, a configuration key that does not exist on the
  holon side.
- **Axis identity is double-owned.** `AX-001`–`AX-005` exist in both `goal-pipeline/axes/`
  and `lens/axes/` with identical `id`, `title`, `name` and `lifeos_key` values
  (`axis-psychological` … `axis-systemic`), but **different state vocabularies** — holon
  `proposed/stated/current/superseded`, the sidecar `named/stated/attested/retired` — and
  different field sets: the sidecar's carry `stage_lines` and `reading_state`, holon's carry
  `capacity`, `rate_metric`, `rate_target` and `review`.

**Verdict.** A good tool with a fatal, measured defect, and it is the wrong *owner* of axis
identity. It should be bound to a decision, not allowed to be one.

## 4. The comparison

|Question|A: first-class capability|B: instance-local|C: sidecar|
|---|---|---|---|
|Who owns the `Access = Sealed` rule?|the kernel, enforceable|the operator, by convention|nobody — unfiltered today|
|Where does the data live?|`$HOLON_HOME/capabilities/logbook/`|`$HOLON_HOME`|Notion, read live, mirrored B-side|
|Publication exposure|kernel code only, but the repo is public|none — instance is not a git repo|none today — no remote; breaks the moment one is added|
|Already built?|seam + contract, dormant|instance discipline + `operator-context.md`|blueprint, 4 kinds, CLI, tests|
|Blocks on|`BLUEPRINTS` entry, backup `TREES`, an access filter|nothing structural|nothing structural|
|Feeds the context bundle?|yes, by contract|yes, if the seam is activated|no — no route exists|
|Honours the existing R-6 ruling?|"add read commands only when one does"|yes — it stays dormant|yes — it stays out of A|

No option is wrong. They answer different questions, and the honest architecture is that
**they are sequential phases of one answer**, not three rivals.

## 5. The proposal

**A hybrid, in three phases, with the privacy work first.**

### Phase 0 — stop the bleeding (before anything else)

The public repo's unpushed history already carries sealed rows. This is not a phase of the
architecture; it is a precondition for any of them. Measured, file by file, in the committed
tree of `main`: 116 of 116 sealed page ids appear in `_kernel/plan.json`,
`_kernel/rows_cache.json`, `_kernel/streams/logbook_rows.json`,
`_kernel/checkpoints/migrate.json`, `_kernel/pages/Logbook.jsonl` and `_kernel/plan_report.txt`;
115 in `_kernel/checkpoints/restore_area.json` and `_kernel/checkpoints/v2_areas.json`; 111 in
`_kernel/checkpoints/content_to_body.json`; 37 in `_kernel/streams/logbook_state.json`; 28 in
`_kernel/verify.txt`; 8 in `_kernel/evidence4.txt`; 1 in `_kernel/investigation.txt`. Sealed
**text** (40-character prefix) appears 116 times in `_kernel/pages/Logbook.jsonl` and
`_kernel/plan_report.txt`, 48 times in `_kernel/plan.json` and `_kernel/verify.txt`.

`origin/main` is **clean** (measured: 0 sealed ids, 0 sealed texts across the whole tree).
`main` is 7 commits ahead and **unpushed**. `git-filter-repo` is available on this machine.

The full remediation is the companion record
`docs/design/2026-11-10-the-sealed-rows-leave-the-publication-path.md`. In short: remove
`_kernel/` from the tree, add a `.gitignore` rule so it cannot come back, and rewrite the
seven unpushed commits' history — no push until that is done.

### Phase 1 — make the access boundary part of the data

Before any reader exists, `Sealed` must be a property of the **materialised store**, not a
filter every reader remembers to apply. Concretely, for the instance-local store the
materialiser must carry an `access` column (or an equivalent), populated from the source's
`Access` property, and the kernel's SELECT must exclude `Sealed` rows **in SQL**, so the
exclusion is in the one place the contract already pins.

This is the correction that §2.1 demands: the B-side mirror carries all 116 sealed rows with
no marker, and holon's own SELECT against it returns 5 of 5 sealed rows in the top 5. A
store without the marker cannot be filtered by a reader that does not have it.

### Phase 2 — the capability, bounded

When Phase 1's store exists with the marker, the seam activates and **Option A** becomes the
destination:

- The `meta` table carries `api_version = "1"` so `holon doctor` accepts the store.
- `pack_extstore` continues to pin the column list; adding an `access` column is a CONTRACT
  §9a version bump, which is the mechanism R-6 built for exactly this.
- `capabilities/` joins `backup.py`'s `TREES` so the store is carried by `holon backup`.
- A `logbook` blueprint is added to `BLUEPRINTS` **only if** the store needs a genome kind of
  its own. It does not today: the Logbook is evidence, and the genome's records are decisions.
  The one thing the Logbook should drive is the **goal-pipeline's** `lifeos_key` join, which
  already exists.
- The sidecar stays where it is, **bound and filtered**: it keeps its `Type`→axis map, and
  gains the `Access` filter it never had. It is a lens over the Logbook, not an owner of it.

### The instance-local home, which is where the data actually goes

Option B is the *storage* decision inside the hybrid: the materialised store lives in
`$HOLON_HOME/capabilities/logbook/logbook.db`, which is instance state, not distribution
state. This satisfies both `AGENTS.md`'s "no state lives here" and the instance's own
`operator-context.md` routing, and it is why the capability can be shipped in a public repo
without the data ever being in it.

### The sidecar's role, stated precisely

`stage-diagnostics` remains a **reader** of the Logbook with one job: propose which stage the
operator is on, per axis, with the capacity held and the pathology present. It is not the
owner of the Logbook, and after this record it is not the owner of the axes either.

## 6. Decisions requested

1. **The shape**: a hybrid — the CONTRACT §9a seam as the anchor, an instance-local store
   under `$HOLON_HOME`, the sidecar retained as a bound, sealed-filtered reader. Ratify, or
   choose one of §3's pure options instead.
2. **The order**: Phase 0 (history remediation) before Phase 1 (access marker) before Phase 2
   (capability). The order is not negotiable; Phase 2 on its own is a sealed-content
   pipeline.
3. **The access marker**: an `access` column on the materialised store, excluded in SQL at
   the kernel's SELECT, with the CONTRACT §9a version bump that R-6 built for it.
4. **The axis ownership**: holon owns `AX-001`–`AX-005`; the sidecar's `lens/axes/` becomes
   derived or migrated, not co-owned. See the companion record.
5. **The `Channel` mismatch**: CONTRACT §9a's `entries.channel` has no source in the live
   data. Either the materialiser derives it from `Type` (and says so), or CONTRACT §9a is
   amended to name the field that actually exists.

## 7. Method

Read the law docs (`AGENTS.md`, `docs/INTENT.md`, `docs/BYLAWS.md`, `docs/CONTRACT.md`), the
prior design records that already ruled on this seam, and the two corpora (the kernel's, the
sidecar's). Queried the live Notion data source directly for every figure in §1 and for the
leak measurements in §3. Measured the seam's live behaviour by executing holon's own SELECT
against the real B-side database, read-only. Measured the publication surface by extracting
`origin/main` into a scratch tree and running the real lint packs against it — which is how
`is_overlay()` returning `True` on a public checkout was established, and how the scrub
pack's failure to fire on a UUID or a sealed row's text was established. Measured the sealed
exposure in the committed tree blob by blob rather than by reading files. Where a prior
record's claim was contradicted by measurement, the measurement is in the record and the
prior claim is named.

No claim in this record rests on a document's assertion about itself.
