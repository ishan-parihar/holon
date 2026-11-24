---
ID: "AD-008"
Title: "one agent uid for every role, until a role boundary is crossed in practice"
Status: "Active"
Date: "2026-11-24"
Description: "N-2 (partition the runner into observe/act accounts and deliver the run token over an inherited FD) is deliberately deferred. The single-uid posture is accepted while isolation reports no secrets reach and no dead dispatches."
# `binding` names a [checks.class] entry or a test file; `agent-uid` was neither, so the record
# read as enforced because a string was non-empty. The rule that actually enforces this
# falsifier is the doctor's `isolation.secrets` check (it fails when the agent user can read
# a department secret), and a [checks.class] entry cannot name it -- those run a COMMAND, not a
# doctor check. So this is recorded as a waiver naming its real enforcer.
Binding: ""
Waiver: "No [checks.class] entry can name this rule: those run a command, and the enforcement is the doctor check `isolation.secrets` (holon/integrity/doctor.py), which errors when the agent user can read a department secret. Reviewed 2026-11-24: the former binding `agent-uid` named nothing in either place."
Falsifier: "a run token or a department secret observed crossing a role boundary -- a process in an act role reading a verifier's HOLON_RUN_TOKEN from runs/<id>/brief.json or /proc/<pid>/environ, or one department reading another's [secrets.dept.<slug>] env. Any such observation reopens this immediately and N-2 becomes the next change, not a scheduled one"
---

# AD-008: one agent uid for every role, until a role boundary is crossed in practice

Immutable once numbered: a correction is a new record that supersedes this one.

## Context

N-2 is the largest remaining engineering item in the kernel: every role — planner, executor,
verifier — runs as **one** Unix user, so the separation of duties the org chart declares is not
enforced by the operating system. A compromised executor can read a concurrent verifier's
`HOLON_RUN_TOKEN` from `runs/<id>/brief.json`, or another department's secrets from
`/proc/<pid>/environ`, and self-verify.

The remedy is specified and unchanged in
`docs/design/2026-11-23-consolidated-execution-order.md` (row N-2): partition the runner into at
least two accounts (observe/verify vs act), or a transient UID per run, and deliver the run token
over an inherited file descriptor rather than a file on disk.

Two facts argue against doing it now. Isolation already reports **no secrets reach** and **no dead
dispatches**, so the boundary is not currently leaking. And the change touches how the runner spawns
every process, how tokens are delivered, and how ACL reach is computed — a half-finished change
there can lock the agent out of its own instance entirely, which is strictly worse than the posture
it replaces.

## Decision

**Defer N-2.** Do not split the agent's uid as a tail-end patch to other work, and do not begin it
without a record that scopes it first. It is a scheduled change with its own design record, not a
gap to close opportunistically.

## Consequences

- The org chart's separation of duties stays a **policy** boundary, not a kernel-enforced one. Role
  separation is held by the kernel's own checks (one writer per store, the claim gate, the approval
  chain), not by the operating system.
- `doctor` keeps reporting the isolation posture, so the deferral is visible rather than assumed.
- The deferral is **conditional, not permanent**: the falsifier above is an observation, not a date.
  If a role boundary is ever observed to be crossed, this record is superseded by an N-2 build in
  the same change that reports it.
- Nothing else in the plan waits on this. N-2 was the only purely autonomous item left, and the
  remaining must-fix rows are grading, authority and gate re-arm.
