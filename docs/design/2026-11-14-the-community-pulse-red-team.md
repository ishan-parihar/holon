---
status: executed
date: 2026-11-14
---

# The community pulse red-team — 2026-11-14

**What this repo does:** the community-loo department's pulse — the facilitation lane that reads the Telegram group, judges the opening, drafts the Q'uo reply, sends it through the gated path (or refuses), and records the outcome. **The load assumed:** one department, one pulse every two hours, one operator (the Chair) and three probation employees; one machine (the Holon home), no shared process.

**The evidence:** single-pass, hand-verified against the live Holon home (`~/holon` — an instance, not a git repo) at 2026-11-14 14:22 IST, and against the kernel repo (`~/Documents/github/my-projects/holon`) for the code the pulse runs on. Every count below is read from the live `work.db` opened read-only. Not cross-checked by a second reader.

## The map

- **76 files, 19 scripts, 2 tests, 6 data files** (`departments/community-loo`).
- **1 schedule:** the pulse's wake (`0 */2 * * *`, the LoO Maker, stage `execute`, no template).
- **3 employees:** the LoO Lead, the LoO Maker, the LoO Checker — all `probation`.
- **5 community tasks:** the pulse's work (research, `ready`), the notifier's operation (approve, `ready`), the notifier's plan (done), the operation parent (open), the pulse parent (open).
- **1 CLI:** `cli/loo` (the reader + the corpus search, one file, the Holon home's venv).
- **The surface the reader must learn:** 4 decision records (LO-AD-001…004), 3 gates (the pulse, the curiosity, the outbound), 2 ledgers (the outcomes, the messages), 1 skill (`@community-loo` + 3 moved skills), 2 scripts that are dead weight (the `.bak`, the `__pycache__`).

## Must fix

### 1. The pulse never fires: the wake stands at the execute, the work is at the research
- **What this is:** the pulse's wake fires every two hours and dispatches a body to claim work **at the execute stage**.
- **Problem:** the community's execute-stage work count is **0**; the pulse's work (`tsk_01M7BXA3D735J1P7N7QVXCW243`, "research: The community pulse") is at the **research** stage. The pipeline runs research → shape → plan → approve → execute, so a body woken at the execute finds nothing to claim. Every two hours the lane fires, claims nothing, and the group is not facilitated — the lane reads healthy while doing nothing.
- **Fix:** one row. Delete the execute wake and re-add it at the research stage: `holon schedule add --as emp_01M79F2D3Y0R2259YZZ3ERDF48 --kind wake --cron "0 */2 * * *" --stage research`. The body claims the research, the pipeline carries the work to the execute, and the send/refusal happens where it was designed to.
- **If we skip it:** the community's facilitation stays manual forever; the wake's green heartbeat hides it.

### 2. The notifier's operation waits for a signature the operator has not given
- **What this is:** `Operation: loo-events-notify` is a work node whose plan is done; it sits at the **approve** stage with the approver **`chair`**.
- **Problem:** the notifier is the one piece that posts the calendar digest to topic 43 without a human, and it is blocked at grade 2 — the operator's approval. The plan's intent ("the notifier runs itself") is not what the system will do: the schedule does not exist until the approval, and the approval is the operator's.
- **Fix:** the operator approves it (one `holon task approve`), or the operation is re-filed at grade 1 (the risk low → the LoO Lead's authority 1) so the department approves its own notifier.
- **If we skip it:** the calendar digest never posts; the notifier's code is correct and unrun.

## Should fix

### 3. The `.bak` copy of the gate sits in the scripts (`scripts/qou_pulse_gate.py.bak-before-v2step1`, 11.5 KB)
- **What this is:** a pre-v2 copy of the gate kept beside the live one.
- **Problem:** it names the dead `~/organism/organism/ventures/...` paths; the next reader who opens it (the name reads as history) follows the wrong tree, and the fragmentations rule is one store per fact.
- **Fix:** `rm` it — the graveyard is the history, the live gate is the fact.
- **If we skip it:** 11.5 KB of stale paths wait to be copied back.

### 4. The bytecode cache rides in the scripts (`scripts/__pycache__`, 44 KB)
- **What this is:** the compiled `.pyc` of the gate and the env loader.
- **Problem:** machine-local runtime, not source; it belongs to no store.
- **Fix:** `rm -rf` it (it regenerates).
- **If we skip it:** nothing breaks; 44 KB of noise.

## Nice to have

### 5. The wake's stage is the only dial (the `schedules` row)
- The wake's `template_id` is `None`: it dispatches whatever work stands at its stage. That is the intended shape — the stage is the dial — but it means finding 1's fix is the *only* thing that makes the lane run; there is no second path to test.

Verdict: fix 1 first — the pulse has never run, and the fix is one row.
Lean: -11.5 KB (the .bak), -44 KB (the pycache), 0 dependencies.
Not checked: the group's actual message contents (the read was verified, not read); the curiosity lane's gate (the same shape, not run); the send's live delivery (the gate refuses by design; the delivery path is untested end to end); the `aos.up` dispatch stall (the 70 ready stages are the kernel's, not the community's — outside this audit's named target).