---
title: AOS architecture audit — the segregation and the org-content gap
date: 2026-11-14
status: proposed
tags: [architecture, segregation, cold-start, capability-layer, audit]
---

# AOS architecture audit — the segregation and the org-content gap

**What this audits:** the boundary between the universal distribution (the kernel) and the
instance (`$HOLON_HOME`), and whether that boundary is drawn in the right place for the
organization's *content* — its departments and capabilities.

**Load assumed:** one operator, one machine, one instance. The distribution is published and
meant to be usable by anyone; the instance is the only place the organization exists.

**Coverage:** every claim below is single-pass, hand-verified against the live instance and the
repository (`git ls-files`, `sqlite3 ...?mode=ro`, `du`, direct reads). Not cross-checked by a
second reader.

---

## What the architecture is, measured

| | the distribution (repo) | the instance (`$HOLON_HOME`) |
|---|---|---|
| kernel code | 231 `.py`, 31,084 lines | — |
| CLI commands | 141 | — |
| migrations | 28 | applied to `work.db` / `memory.db` |
| tests | 77 files | — |
| departments | **none** | 11 in the db, 6 on disk |
| capabilities | **none** | 14 trees, **389 `.py`** |
| unit manifests (`bylaws/units/`) | **0 tracked** | 23 |
| bylaw profiles (executive/light/standard) | 3 (the *shapes*) | — |
| driver templates | `adapters/<driver>/driver.toml` × 10 | installed into `config/drivers/` |
| operator context | — | `config/operator-context.md` |
| state (db, runs, backups, keys) | **never tracked** (law) | yes |

The boundary is a **law** (`AGENTS.md`: "Instance specifics stay out of the repo — hosts, paths,
chat ids and keys"), it is **enforced** for harness names (`agnostic.harness` lint pack), and the
overlay is **deprecated** (one checkout; private facts in the instance's
`config/operator-context.md`). Instances move with `holon backup` / `holon restore`, never git.

So the split is real and mostly clean. The gap is a **third category the law never names**:
*organization content* — the departments and the capabilities.

---

## Findings

### Must fix

**1. The org content has no home in the distribution, and the code among it is unversioned**
(`capabilities/`, `departments/` — instance only)

- **What this is:** 389 `.py` files of *code* live in `$HOLON_HOME/capabilities` and
  `$HOLON_HOME/departments`. The repository tracks 231 `.py` and **none of these**.
- **Problem:** they were migrated from a *third* tree (`~/organism/organism/foundations/*`) on
  2026-11-13, and the copy has diverged: of the 42 `infra` scripts, **17 are byte-identical to
  the organism's and 25 differ**. So the de-facto source of 25 code files is an unversioned
  directory inside the instance. Nothing tests them but the pool's own suite (still 13 failures /
  10 errors), and a fresh install can only get them by restoring a backup.
- **Why the law misses it:** the law names *instance specifics* — hosts, paths, chat ids, keys.
  Capability code is none of those, so no gate sees it. `agnostic.harness` only bans harness
  *names*.
- **Fix:** decide the category (below) and give it an owner. Either (a) capability code is
  **general** → it belongs in the distribution (or a versioned capability registry) and the
  instance holds only the installed copy, or (b) it is **user content** → the distribution needs
  a documented "bring your own capability" contract and the divergence is a bug to reconcile.
  Right now it is (b) in principle and (a) in practice.
- **If we skip it:** the organization's own code drifts in a directory nobody versions, and the
  next person to fix a capability cannot tell which copy is the source.

**2. Six departments exist in the org with no tree; three of those can reach nothing**
(`$HOLON_HOME/departments/`)

- **What this is:** the org has 11 departments in `work.db`; 6 have no directory on disk.
- **Problem:** `executive` is db-only by design (the kernel bootstraps it). But `ops`, `tools`,
  `oss-growth`, `pioneer` and `platform-ops` have no tree, and of those **`ops` and `tools` have
  no scope roots and no commands at all** — their agents can reach nothing, and `ops` and
  `platform-ops` hold 0 tasks. `oss-growth` (7 roots), `pioneer` (4) and `platform-ops` (1) reach
  through their unit manifests and capabilities, not a department tree — which may be intended for
  capability-only departments, but nothing says so.
- **Fix:** decide the rule — does every department have a tree, or are capability-only departments
  legal? Then either give the five a tree (a `data/` and `scripts/` at minimum) or make
  `holon dept create` refuse a department whose scope resolves to nothing. Either way, say it in
  one place.
- **If we skip it:** an operator reading the org sees 11 departments and cannot tell which are
  real, which are stubs, and which can do nothing.

**3. There is no seed, so a cold start cannot build an organization — it can only restore one**
(`install.py`, `holon init`)

- **What this is:** `holon init` writes a skeleton config and bootstraps one executive department
  plus the Chair's authority. Nothing else. `git ls-files | grep seed|template` finds no
  department or capability seed.
- **Problem:** the distribution ships the *machinery* (`holon dept create`, `holon venture
  import`) but no *content*. So "install Holon" produces an empty org, and the only way to a
  working one is a backup from an existing instance or a hand-built import from a third tree.
  That is why the cold-start story is "restore", not "install".
- **Fix:** either accept restore as the only path (and say so in the install docs), or add an org
  template — a small `catalogs/` in the distribution with the standard departments and
  capabilities, and a `holon init --org <name>` that instantiates it.
- **If we skip it:** every new deployment is a copy of this one, and the distribution cannot
  stand on its own.

### Should fix

**4. Two names mean two different things across the boundary**
(`adapters/`, `genome/`)

- **What this is:** `adapters/` is the *driver template* in the repo and the *installed home* in
  the instance. `genome/` is the kernel's *kinds and blueprints* in the repo and a *derived
  registry* in the instance.
- **Problem:** a reader who sees `adapters/deepseek-harness/` in both places cannot tell which is
  which, and the kernel actually reads drivers from `config/drivers/`, not `adapters/` — so the
  name points at neither the template nor the definition.
- **Fix:** rename the repo's template tree (`adapters/` → `drivers/` or `driver-templates/`), or
  the instance's home tree. One name, one meaning.
- **If we skip it:** the boundary is legible only to someone who already knows it.

**5. The org content's source is a third tree nobody owns**
(`~/organism/organism/foundations/*`)

- **What this is:** the capability code came from the organism's foundations pools. That tree is
  not the distribution and not the instance, and the copy in the instance has diverged from it.
- **Problem:** two copies of the same code with no owner and no direction of copy — the exact
  "same fact held by two systems" the recorded-data rule forbids.
- **Fix:** pick one owner. If the organism is retiring (it is mostly `archive/` now), the
  instance's capability tree becomes the source and the divergence is closed by deleting the
  organism's copy or marking it superseded.
- **If we skip it:** the next fix lands in one copy and the other silently rots.

**6. The capability layer's service contract is unversioned too**
(`bylaws/units/*.toml`, 23 manifests)

- **What this is:** the unit manifests define what each capability is, its root, its services and
  its health — the contract the kernel reads for scope, isolation and the registry.
- **Problem:** they live only in the instance, like the capability code. A restore carries them
  (they are in `bylaws/`), but the distribution cannot recreate them and nothing diffs them
  against the capability trees they describe.
- **Fix:** same decision as finding 1 — if capabilities are general, the manifests are general.
- **If we skip it:** the contract and the code can drift apart with nothing noticing.

### Nice to have

**7. The cold-start profile should assert the org-content rule**
(`holon doctor --cold-start`)

- The profile (added 2026-11-14) checks the boundary, departments, employees and a dispatch. It
  does not check that each department has a tree or a scope — the finding-2 gap. One more check
  closes it.
- **If we skip it:** a department that can reach nothing passes the cold-start gate.

---

## Verdict

**The kernel/instance split is clean and enforced; the org-content split is not drawn at all.**
The distribution ships the machinery and the instance ships the organization, but there is no
rule saying which of those the *capabilities* are — and in practice the capability code is general
architecture living in user storage, unversioned, with its source in a third tree. That is the one
thing to fix before the architecture can be called disciplined.

## Lean

No deletions proposed. The fix is one decision (the org-content category) plus the enforcement of
it, not more code.

## Not checked

The 13 remaining pool test failures (missing scripts); the `audit.chain` fork; the other agent's
concurrent work in the same tree; whether the operator intends the capability tree to be
org content or general (that is the Chair's decision, not the audit's).

---

# Implementation plan

Ordered by dependency. Each step is small enough to land on its own.

## Phase 0 — decide the category (Chair, one sitting)

Answer one question and write it into `AGENTS.md` beside the instance-specifics law:

> **Is a capability general architecture or user content?**

- **If general:** capability code + unit manifests belong in the distribution (or a versioned
  capability registry); the instance holds the installed copy; cold start installs them.
- **If user content:** the distribution ships a documented "bring your own capability" contract;
  the divergence from the organism is a bug to reconcile, not a fact to document.

Everything below assumes **general**, because that is what the code already does. If the Chair
chooses *user content*, Phases 1–2 shrink to a documentation change.

## Phase 1 — give the org content a versioned home

1. **Create `capabilities/` in the distribution** (a source tree, mirroring
   `$HOLON_HOME/capabilities/`), and move the 389 `.py` there. Keep the instance's copy as the
   installed artifact, installed by a new `holon capability install <name>` (mirroring the driver
   install), or by the existing adapter installer.
2. **Reconcile the 25 diverged files**: diff each against the organism's copy, keep the instance's
   version (it is the one that runs), and record the decision per file in the manifest note
   (the `infra` note already does this — extend the pattern).
3. **Move the 23 unit manifests** into the same source tree (`capabilities/<name>/unit.toml`), so
   the contract and the code are one unit.
4. **Guard:** a lint that fails when a `.py` under `$HOLON_HOME/capabilities` is not also in the
   distribution (the inverse of the current "no harness named in the kernel" law).

**Done when:** `git ls-files capabilities/` is non-empty, the instance's capability tree matches
it, and a fresh checkout can install a capability.

## Phase 2 — make the cold start install, not just restore

5. **Add an org template** (`catalogs/standard/` in the distribution): the standard department
   set, each with a mission and a profile, plus the capability list.
6. **`holon init --org standard`** instantiates it: creates the departments, installs the
   capabilities, writes the unit manifests. (Today `holon init` creates one executive department
   and stops.)
7. **Keep restore as the other path**, and document the choice: *install* for a new org, *restore*
   for this one.

**Done when:** a fresh `holon init --org standard` produces an org whose `doctor --cold-start` is
green, without a backup.

## Phase 3 — fix the tree-less departments

8. **Decide the rule** (finding 2): every department has a tree, or capability-only is legal.
9. **If every department has a tree:** `holon dept create` makes `data/` and `scripts/` and
   refuses a scope that resolves to nothing.
10. **If capability-only is legal:** `holon doctor --cold-start` says so per department, and
    `holon dept create` warns when the scope is empty.
11. **Close the loop in the profile:** the cold-start check asserts each department has either a
    tree or a named capability (finding 7).

**Done when:** `holon dept list` shows every department with a tree or a capability, and the
cold-start profile fails on one that has neither.

## Phase 4 — the naming seams

12. **Rename the repo's `adapters/` template tree** to `drivers/` (or `driver-templates/`), so
    `adapters/` means the installed home only. Update the installer and the docs.
13. **Same for `genome/`**: the repo's `genome/kinds` and the instance's `genome/registry` get
    distinct names, or the instance's derived tree moves under `execution/` (where derived state
    already lives).
14. **Guard:** a lint that fails when a path segment means two things across the boundary.

**Done when:** no top-level name exists in both the repo and the instance with different meanings.

## Phase 5 — enforcement

15. **Extend the cold-start profile** with the org-content checks (findings 2, 7).
16. **Add the boundary lint** (finding 1's guard): capability code in the instance must be
    installed from the distribution.
17. **Document the whole boundary in one place** — `AGENTS.md` gets the third category (org
    content) beside the instance-specifics law, with the rule and the enforcement.

**Done when:** `holon lint --strict` and `holon doctor --cold-start` both fail on a violation of
each rule, and pass on the live instance.

---

## Sequencing note

Phase 0 is a Chair decision and blocks nothing else from being *started*, but Phases 1–2 change
shape depending on the answer. Phases 3–5 are independent of the decision and can land first.
The smallest useful first step is **Phase 3** (it is a rule, not a migration) plus **Phase 4**
(the renaming is mechanical), then the Phase 0 decision, then the migration.