---
status: proposed
date: 2026-11-10
description: "The 116 sealed Logbook rows are already in this public repository's unpushed history. The exposure is measured file by file, the scrub gate is proven not to catch it, and a four-step remediation is proposed before any push."
tags: [privacy, sealed, git-history, publication, remediation]
pair: 2026-11-10-the-logbook-architecture
---

# The sealed rows leave the publication path

2026-11-10. **This is the precondition for everything in the companion architecture record.**
It describes a defect in the publication path of a public repository, measures it, and proposes
the remediation. It proposes; it does not execute — a history rewrite on a public repository is
the Chair's call, and nothing here has been rewritten.

## 1. The defect, stated precisely

This repository is public (`ishan-parihar/holon`, `visibility: PUBLIC`). Its `main` branch is
**7 commits ahead of `origin/main` and unpushed**. Those commits carry a directory called
`_kernel/` — 159 files, the working artefacts of a Logbook migration — and **116 rows of the
operator's sealed psychological data are in them, in full text.**

The 116 sealed rows are the rows whose Notion `Access` property is `Sealed`. Measured live on
2026-11-10: 110 of the 116 are `Type = Mind`, 4 are `System`, 1 is `Body`, 1 is `Activity`.
The `mood-snapshot` family is **entirely** inside this set — 96 sealed rows carry the string in
`Summary`, 110 carry it in `Name`, and **no non-sealed row carries it anywhere**.

### What is exposed, measured blob by blob

Not by reading files — by extracting every blob in the committed tree of `main` and searching
each one for the 116 sealed page ids and for each sealed row's first 40 characters of text.

**Sealed page ids present:**

|File|Sealed ids|
|---|---|
|`_kernel/checkpoints/migrate.json`|116|
|`_kernel/pages/Logbook.jsonl`|116|
|`_kernel/plan.json`|116|
|`_kernel/rows_cache.json`|116|
|`_kernel/streams/logbook_rows.json`|116|
|`_kernel/checkpoints/restore_area.json`|115|
|`_kernel/checkpoints/v2_areas.json`|115|
|`_kernel/checkpoints/content_to_body.json`|111|
|`_kernel/streams/logbook_state.json`|37|
|`_kernel/verify.txt`|28|
|`_kernel/evidence4.txt`|8|
|`_kernel/investigation.txt`|1|

**Sealed text (40-character prefix) present:**

|File|Sealed texts|
|---|---|
|`_kernel/pages/Logbook.jsonl`|116|
|`_kernel/plan_report.txt`|116|
|`_kernel/plan.json`|48|
|`_kernel/verify.txt`|48|
|`_kernel/evidence4.txt`|8|
|`_kernel/investigation.txt`|1|
|`_kernel/rows_cache.json`|1|
|`_kernel/streams/logbook_rows.json`|1|

Every one of the 116 sealed rows is recoverable from `_kernel/pages/Logbook.jsonl` alone.

### The good news, measured

**`origin/main` is clean.** Every blob in `origin/main` was searched: **0 sealed ids, 0 sealed
texts**. The remote has never received this data. `_kernel/` has never been on the remote
(`git ls-tree -r --name-only origin/main | grep -c '^_kernel/'` → 0).

**No credential shape leaked.** The unpushed tree was searched for `secret_*`, `ntn_*` and
`token:secret` patterns: none. The Notion token lives in the instance's own key file, not in
the tree.

**The sidecar and the B-side runtime are clean.** `stage-diagnostics`' 91 tracked files contain
none of the sealed ids and none of the sealed texts. The `organism` repository's tracked
flight-ledger files contain none either. Both hold the data only in untracked databases.

## 2. Why the gates did not catch it

Three gates exist, and all three were measured rather than assumed.

### 2.1 The scrub pack does not fire on this content

`holon/integrity/lint.py`'s content rules are `HOME_PATH`, `CHAT_ID`, `TOKEN`, `SYNTHETIC` and
`CHAT_ANCHOR`. They cover a host's home path, a bot-token shape, and a chat id. **There is no
rule for a UUID and no rule for sealed content.**

Measured on an extracted `origin/main` tree, with a probe document carrying the data-source id
and a sealed row's text:

```
WARN scrub.home  docs/design/2026-11-09-probe.md: names a host's home directory
0 errors, 1 warnings
```

The data-source id and the sealed row's text produced **no finding at all**. The host path
produced a warning, not an error.

### 2.2 The warning is not a failure, because the tree self-identifies as an overlay

`is_overlay()` returns `True` when either `PERSONAL.md` or `scripts/sync-public.sh` exists at
the repository root. **Both are committed to `origin/main`.** Measured on an extracted
`origin/main` tree: `is_overlay()` → `True`.

So `lint --strict` on the public tree downgrades every `scrub.*` finding to a warning and
exits 0. The scrub law is therefore not a publish gate here.

`PERSONAL.md` says so itself, in the row describing the retired two-repo split: *"The scrub law
was **never a publish gate** — `lint.py` deliberately disables `scrub.*` on an overlay … What
actually kept private material private was that it was simply never committed here."* That
sentence is the correct description of the law's reach, and it is also the reason this defect
was possible: the protection that worked was **never committing the data**, and the seven
unpushed commits broke that.

### 2.3 The citation guard does not fire either

The citation guard (`tests/test_integrity.py`) skips when `lint.is_overlay()` is true. On this
repository it is always true, so the guard has never run here — including in CI, which checks
out the same tree.

None of this is an argument against the gates. They are correct about what they cover. The
finding is that **the gates do not cover "a sealed row's text was committed"**, and no gate was
ever supposed to: the design assumed the data would never be committed at all.

## 3. The remediation

Four steps. Step 1 is reversible; steps 2–4 are not, and are the Chair's to authorise.

### Step 1 — remove `_kernel/` from the tree, and keep it out

`_kernel/` is working state, not source. Nothing shipped imports it: a grep for `_kernel`
across `holon/`, `tests/`, `adapters/`, `scripts/`, `docs/`, `genome/` and `genome.toml` finds
no reference to the directory, and a grep for `tools/` finds no shipped module importing it.
`tools/` is the same kind of artefact — 76 files, migration and verification scripts, 72
distinct UUIDs, not imported by anything shipped.

So:

```
git rm -r --cached _kernel tools
printf '\n# Logbook migration working state: never committed (carries sealed rows).\n_kernel/\ntools/\n' >> .gitignore
git add .gitignore
git commit -m "chore: keep the Logbook migration working state out of the repository"
```

The `.gitignore` rule is the durable half. Without it, the next `git add -A` brings the data
back, and the defect returns silently.

### Step 2 — rewrite the seven unpushed commits

Because `_kernel/` entered in `03977c4` and was carried forward, removing it in a new commit
is not enough: the blobs remain in history, and a `git clone` of the pushed branch would carry
them. The seven unpushed commits must be rewritten so the directory never appears in any of
them.

`git-filter-repo` is installed on this machine (`/usr/bin/git-filter-repo`, importable). The
rewrite is a directory-removal filter over the range `origin/main..main`. `git-filter-repo`
rewrites and expires reflogs, so the backup it leaves must be taken first, and the operation
must be run on a **fresh clone**, not on the working checkout — a rewrite in place leaves the
old objects in the working tree's object store until they are pruned.

### Step 3 — verify, then push

The verification is not "the rewrite succeeded". It is:

- Every blob in the rewritten tree searched for the 116 sealed ids and the 116 sealed text
  prefixes: **0 hits**.
- Every blob in the rewritten tree searched for UUID shapes and credential shapes: 0 hits for
  credentials; the UUID count should be 0 (measured on `origin/main` today: 0).
- `lint --strict` still 0 errors.
- The unit suite still green.

Then push. **Do not push before this verification passes.**

### Step 4 — decide whether the gates should learn to catch this

This is a separate, smaller question, and it is a genuine design choice rather than a defect
fix. Two options:

1. **Leave the gates alone.** The scrub law is about *instance specifics in published prose*.
   A sealed row is not prose; it is data. The design's answer was "never commit it", and
   Step 1's `.gitignore` rule restores that answer durably.
2. **Teach the scrub pack a rule for sealed content.** The pack would need to know what a
   sealed row looks like, which means the rule itself would have to carry sealed data — or a
   shape of it. That is the trap: a rule that detects sealed text must embed enough of sealed
   text to match it.

Option 1 is the recommendation, with one addition: a **`_kernel/`-style rule** is worth having
because it is structural, not content-based. A rule that says "this tree carries a working
directory whose name matches a migration artefact" is checkable without carrying any of the
data. The `genome.toml` `[core] never_commit` list already carries globs
(`"**/__pycache__/**", "build/**", "**/*.genome-lock", ".genome/**"`) — `_kernel/` and `tools/`
belong on that list, and `genome close` already honours it.

## 4. What was deliberately not done

- **No history was rewritten.** That is the Chair's decision, and it is irreversible.
- **No push was attempted.** `main` remains 7 ahead of `origin/main`, unpushed.
- **No file was deleted.** The `_kernel/` tree is intact on disk; only the plan is to
  untrack it.
- **No credential was rotated**, because none leaked (measured).

## 5. The one-line version

**The data is in the local history of a public repository and has never been pushed. A
four-step removal — untrack, rewrite, verify, push — takes it out, and the `.gitignore` rule
is what keeps it out. The gates did not fail here; they were never asked this question, and
the honest fix is the one that restores the assumption they were written under.**

## 6. Method

The exposure was measured by extracting every blob in the committed tree of `main` and
searching each for the 116 sealed page ids and the 116 sealed 40-character text prefixes, not
by reading the files. The clean state of `origin/main` was measured the same way. The gate
behaviour was measured by extracting `origin/main` into a scratch tree and running the real
lint packs and the real test against it, with probe documents carrying a host path, a
data-source id and a sealed row's text — so the "does it fire?" question was answered by
execution rather than by reading the regexes. The `_kernel/` and `tools/` directories were
checked for inbound references from shipped code before being recommended for removal.
