### 1. Which of the open rulings in B-ASK does the new evidence change?

- **Verdict**: unchanged
- **Reason**: In `# SECTION A-STATE`, `# SECTION C-LAW`, and `# SECTION D-EVIDENCE`, binding AD-006 to `tools/invariants/four-axes-current.py` neither satisfies R3's conditions on a future AD-007 draft nor renders AD-007 moot (**R3: unchanged**), while `0011_dream_lease.sql` and `8d3a350` show new migrations still land without an explicit migration step or pre-migration snapshot (**R7: unchanged**, though an older launcher already errors with `"migrated by a newer Holon"`). Likewise, `0011_dream_lease.sql` adds dream crash/lease safety without meeting R16's reader and lift bar against `76 %` never-recalled items (`1,795` of `2,374`, `[LIVE]`, `# SECTION B-ASK`, R16) (**R16: unchanged**), `holon lint --strict` reaches `0` errors alongside `215` unsplit warnings (`[LIVE]`, `# SECTION A-STATE`) while K3 keeps the suite from gating (**R4, R15: unchanged**), and no new evidence in `# SECTION A-STATE` alters **R1–R2, R5–R6, or R8–R14** (all **unchanged**).
- **What would change it**: An authored AD-007 draft with its own operative ruling, binding, and falsifier (R3); a shipped explicit migration step and pre-migration snapshot removing migrate-on-DB-open (R7); a dream reader plus measured recall lift (R16); an overlay vs non-overlay breakdown of the `215` warnings plus a CI gate (R4, R15); or the missing denominators/slices named per row in `# SECTION B-ASK` (R1–R2, R5–R6, R8–R14).

### 2. Is "fully bound" the same as "enforced"?

- **Verdict**: not in evidence
- **Reason**: `# SECTION C-LAW` only excerpts AD-006's decision body (lines 32–50, without frontmatter or callers) and `# SECTION D-EVIDENCE` shows `tools/invariants/four-axes-current.py` only as a standalone script ("so a caller can gate on it"), providing no artefact proving `holon lint`, `genome lint`, CI, or any hook actually invokes bound scripts rather than checking `binding:` presence. Even `# SECTION A-STATE` shows `ec847ad`'s test guards (`test_the_corpus_has_no_unbound_record`, `test_no_initiative_compounds_a_superseded_axis`) only check binding presence and axis references, while K3 stalls the full suite (`40`-minute runs, `[LIVE]`) and K4 fails `test_integrity.Lint` and `test_integrity.Doctor` on `main`.
- **What would change it**: The `holon lint`, `genome lint`, or CI runner implementation showing subprocess execution of every `binding:`/`meta-invariant:` script with non-zero exit propagation, plus live run output at `ec847ad` (note also `# SECTION D-EVIDENCE` lines 53–64 of `four-axes-current.py` silently exit `0` if an unexpected extra `current` axis is added, contrary to lines 15–16).

### 3. The register is stale (M1–M4 open despite being built). What is the smallest mechanism to stop drift?

- **Verdict**: not in evidence
- **Reason**: What `genome lint`'s `register` pack inspects is absent from the pack, though `# SECTION A-STATE` §4 verified M1–M4 "by reading the code, not the prose," indicating `register` checks register syntax rather than repo deliverables. Mirroring `# SECTION D-EVIDENCE`'s `binding:` falsifier pattern, the smallest mechanism is requiring each `open` register row to declare its concrete completion probes (paths, migrations, CLI verbs, or tests—e.g. M3 requiring both `0009_dream.sql` and `0011_dream_lease.sql` plus lease tests so half-built rows do not falsely close) and having `genome lint`'s `register` pack flag any `open` row whose declared probes all exist and pass.
- **What would change it**: The source of `genome lint`'s `register` pack and the M1–M4 register entries showing whether deliverable/test-presence probes are already supported or blocked by prose-only row schemas.

### 4. The two-tier gate: is 215 warnings on 0 errors a healthy steady state or reclassification?

- **Verdict**: not in evidence
- **Reason**: `# SECTION A-STATE` reports `holon lint --strict` moving from `5` errors (`[PRIOR]`, §2) to `0` (`[LIVE]`) while warnings more than doubled from `105` (`93` overlay + `12` non-overlay in `# SECTION B-ASK`, R4/R15, `[PRIOR]`) to `215` (`[LIVE]`) without an overlay/non-overlay or per-rule diff, so healthy growth vs error-to-warning reclassification cannot be settled. Missing that breakdown, subtracting all `69 × scrub.home` (`# SECTION A-STATE` §3, mostly inside the `53` untracked files in §5, `[LIVE]`) under the stated assumption that none were already in the `105` prior warnings still leaves `41` unexplained new warnings, and `--strict` passing at `215` warnings shows R4's scoped zero-tolerance gate is not enforced either way.
- **What would change it**: A per-rule and per-path (overlay vs non-overlay; tracked vs the `53` untracked files) diff of `holon lint --strict` between `a787772` and `ec847ad`, plus the commit history showing how the `5` prior errors were resolved or downgraded.

### 5. What is mis-ranked in A-STATE?

- **Verdict**: changed
- **Reason**: `# SECTION A-STATE`'s **§6 (Incident)** must move to **#1 (above K1–K5)** because `git checkout -- .` reverted `30` modified files (`[LIVE]`) including `service.py`, `decisions.py`, and `doctor.py`—the exact files behind K2, K5, and K4's `Doctor` failure—falsifying §6's claim that "it does not change any row above" while `git fsck` dangling commits sit unexamined under a shrinking recovery window. Within §1, **K3** (`40`-minute stalling suite that "cannot gate", `[LIVE]`) and **K5** (`pass_bar` model-vs-lane choice, which contradicts K2's instruction to port the lane version) must precede **K2** and **K1** (whose `19`-test `test_decider_state_cap.py` is still an untracked §5 file, `[LIVE]`).
- **What would change it**: Auditing the `git fsck` dangling commits and peer worktrees to prove none of the `30` discarded edits touched K2/K5 (`pass_bar` in `service.py`/`decisions.py`) or K4 (`doctor.py`), plus confirmation that `verify_pass_rate` (K3) is excluded from CI gating and K1's untracked file is slated to commit to `main`.

---

### The one thing the pack does not know that it should

**Does any unit in the live `$HOLON_HOME` instance currently configure a decision lane and reach `service._judge` on `ec847ad`?** `# SECTION A-STATE` (K2) admits the `118` passing tests (`[LIVE]`) only pass because no test fixture configures a lane while `service._judge` calls non-existent `self.decider.pass_bar(self.decider.answered_by)`: if any live lane runs on `ec847ad`, `main` is actively crashing in production behind green lint and test signals (vaulting K5+K2 ahead of R7, R4, R3, K1, and K3), whereas if no live unit configures a lane either (like §2's callerless local decision lane), K2/K5 have zero live blast radius and drop behind K3, K4, R7, and R4.