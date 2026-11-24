---
id: AD-007
status: active
title: a topic is a rendering of kernel-bound identity
date: 2026-11-24
# `binding` names the `[checks.class]` entry that runs this record's rule on the live instance, or
# a test file that exists in this distribution. AD-007 has no `[checks.class]` entry: it is a
# direction change whose mechanism is the topic binding in `Org` (migration 0041, `holon topic
# bind`) and whose guard is `tests/test_topics.py`, which exists and asserts the rule directly --
# `test_the_row_records_who_minted_it`, `test_a_topic_cannot_bind_to_a_ghost`,
# `test_two_agents_in_one_group_stay_separate` among eleven cases. Naming it is honest in a way an
# empty field was not: `doctor`'s `ad.unbound` now verifies that a binding RESOLVES (a checks.class
# entry the instance runs, or a test file present here), so a record cannot read as enforced
# because a string is non-empty.
binding: "tests/test_topics.py"
subject: "adapters/telegram (the surface that renders a topic) and holon/execution/org.py (the kernel that mints the binding)"
waiver: ""
falsifier: "a topic whose emp:<id> was inferred from a platform-side channel id rather than minted by the kernel -- if observed, identity has been re-derived from the platform and the 2026-10-22 rejection applies again"
evidence: "migration 0041_topic_bindings.sql; Org.bind_topic refuses a re-bind and records minted_by='kernel'; the freshness guard and the caller census (2026-11-24) both measured the binding having no live caller before this row"
---


# AD-007: a topic is a rendering of kernel-bound identity

Immutable once numbered: a correction is a new record that supersedes this one.

## Context

Two of the Chair's own records disagree, and the disagreement is load-bearing.

`docs/design/2026-10-22-the-chair-channel-plan.md` §2 rejected **a Telegram thread per agent** as a
topology: *"a per-agent thread's only distinguishing feature — who is speaking — is already the one
thing the kernel binds to an authenticated identity ... A thread that re-derives "who" from a
platform-side channel id builds a second identity beside the one the kernel enforces, and the
regression ledger is a catalogue of that failure."* It accepted the same idea as a **rendering**:
*"A thread per employee rendered by the adapter from `messages.sender` keeps identity in the kernel
and adds nothing to the trust surface."*

On 2026-11-23 the Chair chose the topology: **"one topic per agent, in a supergroup"** — adapter
learns `message_thread_id` and `createForumTopic`, and any employee or HOD may be a conversation
target. That is a direction change between two records of the same author, and the 2026-11-23
rulings round (Hydrogen, R2) independently reached the same objection from the security side: a
chat-keyed confirmation state plus a shared group lets a tap in one topic execute a confirmation
armed in another.

`CONTRACT.md` §6a already holds the governing rule for messages: *"The sender is the kernel's
assertion, never the body's claim ... A runtime that renders messages must read `messages.sender`
and `messages.task_id` — the two links that exist — and must not re-derive identity from its own
platform-side handle."* Nothing stated it for the topic, because the topic is the platform-side
handle this decision introduces.

## Decision

**A Telegram forum topic may exist per employee or HOD. The mapping `topic_id -> emp:<id>` is
minted by the kernel at topic creation. The adapter stores that mapping; it never derives identity
from the topic, only looks up a mapping the kernel made.**

Three consequences follow directly, and each is testable:

1. **The adapter may not decide who is speaking.** A topic with no kernel-minted mapping renders a
   refusal, never a guess. `emp:chair` stays rejected (`msg reply --as chair` from the Chair is
   refused, guarded by a test), and the Chair's own identity still comes from `chair-check`.
2. **A topic grants nothing.** It is a rendering surface. Authority, reach and identity remain the
   kernel's, read through `charter authority` and the actor class in the registry (law 8).
3. **The confirmation state is keyed by `(chat, topic)`, not by `chat`.** A confirmation armed in
   one topic must be consumed by a message in *that* topic. This is the defect Hydrogen's R2 named,
   and it is a consequence of the decision rather than an extra: a shared slot would let a tap in
   one topic execute another topic's write.

## Consequences

**What this reverses, and how narrowly.** It reverses the *topology* half of 2026-10-22 §2 and
leaves its reasoning whole. The record rejected re-deriving identity from a platform-side channel
id; this record forbids exactly that, and names the falsifier that would prove it had happened. The
2026-10-22 record's own accepted alternative — a thread rendered from `messages.sender` — is what
this authorises, with `messages.sender` replaced by a kernel-minted mapping. Nothing else in that
record changes.

**What it costs.** The adapter grows a mapping it must persist beside its offset, and a topic that
loses its mapping must fail closed rather than fall back to the Chair. That is a small, honest cost:
the alternative is a platform-side handle deciding who may approve work.

**What it does not permit.** A topic that answers as an employee; a topic that widens authority; a
topic whose existence grants reach; or any path where Telegram decides who is speaking. Those are
the regression-ledger failures the 2026-10-22 record catalogued, and they stay failures.

**Why a record and not a comment.** Two dated records disagree, both the Chair's, and the port that
follows cannot satisfy both silently. A third deviation is the specific failure this record exists
to prevent — the 2026-11-23 audit's own words: *"a port that does not name that reversal will
re-deviate."*

## Orthogonality

CONTRACT 6a already forbids re-deriving identity from a platform-side handle for MESSAGES; nothing states the same rule for a TOPIC, which is the new platform-side handle the 2026-11-23 supergroup decision introduces. The record binds the topic dimension to 6a rather than restating it. (recon R11240222015fe: telegram forum topic bound to an employee identity)

## Revisions

- 2026-11-24: created
