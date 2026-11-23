# E-1 ADDENDUM — the hermes mechanism, audited (closes ASK-1's pending half)

This closes the **PENDING** row in §E-1. The pack was sent and answered without it, so per the
protocol this is an addendum to the round, not a rebuild: the reviewer ruled ASK-1 **"NOT IN
EVIDENCE"** and was right, and this is the evidence they asked for.

Audited read-only by a subagent with a fresh context. **Every claim below was re-verified here
against the tree** — the three that carry the plan are marked ✅.

## 1. The Chair's sentence is three mechanisms, and only one is expensive

The operator's requirement, verbatim: *"change its employee or HOD that I want to interact with,
along with having multiple parallel threads, so that I can interact with multiple agents at once."*

| clause | hermes mechanism | where | cost to holon |
|---|---|---|---|
| "change agent" | **profiles** — a *directory*, not a table | `hermes_cli/profiles.py` (2,344 L); routing rule `gateway/profile_routing.py` (**192 L**); frozen identity `gateway/session_identity.py` (350 L) | **cheap** — port the 192-line matcher, not the 2,344-line registry |
| "N parallel threads" | **session keys with a thread component + a per-session turn lease** | `gateway/session.py:701-770` (**70 L** key builder); `gateway/session_dm_threads.py` (**124 L**); `gateway/turn_lease.py` (**179 L**) | **moderate** — the lease is a rewrite, the key is a copy |
| "several agents at once" | **Bot Mode / hosted rooms** (~3,800 L over SQLite + Electron) | `hosted_room_*` | **do not port** — not what was asked |

Switching agent in hermes is `hermes profile use <name>` on the CLI; `/profile` in a chat only
*reports*. So the operator's "change the employee I interact with" is, in hermes's own terms, a
**profile switch** — and hermes deliberately keeps it out of the chat surface.

## 2. The three facts that overturn a naive port ✅

**2.1 holon has no asyncio at all.** ✅ Measured: `grep -rn "import asyncio\|asyncio\." holon/` →
**0 hits**. The only concurrency primitives in the kernel are `threading.Lock`/`Event` in
`core/ids.py` and `execution/isolation.py`. So `turn_lease.py` **cannot be copied** — its
`asyncio.Lock`-per-session state machine has to be rewritten on `threading.Lock` +
`Event.wait(timeout)`. Budget ~80 lines, not 179.

**2.2 The agent registry already exists in holon.** ✅ `employees` + `departments.head_id` +
`holon dispatch --as emp:<id>` + `hr reassign`. Hermes's 2,344-line profile module is a
**filesystem** registry (`~/.hermes/profiles/<name>/`) that holon has no reason to grow. Port the
40-line matcher; never the module.

**2.3 holon's chat adapter is one-shot with no thread dimension.** ✅ Matches this pack's §F-2/§F-4
independently: `poll_once` handles one update at a time, state is `self.pending`/`self._nav_stack`
keyed by a single chat id, and every kernel call is a fresh `python -m holon` subprocess.
**"N threads" is an adapter rewrite, not a kernel addition** — otherwise the port ships a key
function nothing calls.

## 3. Laws, verified mechanically rather than by reading

The audit planted probes in a **copy** of holon and ran the real rules:

```
ERRO agnostic.import   holon/_law_probe.py: imports requests (stdlib only)
ERRO agnostic.harness  holon/_law_probe.py: names a harness (hermes)
```

Over every candidate module, **five pass both laws outright**: `turn_lease.py`,
`profile_routing.py`, `session_dm_threads.py`, `session_keys.py`, `session_detached.py`.

`gateway/session.py` trips law 2 — four `hermes_cli` / `hermes_constants` imports at lines
257–273 and 464 — **but the 70-line span the plan needs (701–770) has zero hits and zero
third-party imports.** ✅ Verified here: `sed -n '701,770p' | grep -E "^import|^from|hermes"`
returns nothing.

So the rule is: **copy the span, not the module.** Law 1's trap is the *import chain*
(`session.py:15 → gateway/config.py:15 → hermes_cli/config.py:30 → hermes_yaml.py:10 →
ruamel.yaml`) — you cannot `import session.py` in holon, but the span is clean.

**Must live in `adapters/`:** anything importing aiohttp / openai / fastapi / pydantic / ruamel,
the model-calling chat loop, the profile→home resolver, the whole hosted-room subsystem, and
`createForumTopic` / thread-id transport handling.

## 4. The portable cores, ranked ✅

| # | what | hermes lines | holon lines | needs |
|---|---|---|---|---|
| 1 | thread → session key rule | 217 | **≈120** | one enum |
| 2 | per-session turn lease | 179 | **≈80** rewritten | nothing (threading only) |
| 3 | agent-selection rule | 192 | **≈40** | optional hooks |

**Total: ≈240 lines of new adapter code, zero kernel changes, zero dependencies.** That is the
honest answer to ASK-1, and it is an order of magnitude below "port the feature".

## 5. The reversal a port must name, or it re-deviates

This is the finding that decides whether the port is a port or a third deviation.

`docs/design/2026-10-22-the-chair-channel-plan.md` **§2** says, verbatim:

> **Facet 1 — a Telegram thread per agent.** Rejected as a *topology*, accepted as a *rendering*.
>
> The evidence is that a per-agent thread's only distinguishing feature — who is speaking — is
> already the one thing the kernel binds to an authenticated identity. `cmd_msg_send` passes
> `_sender(args, k)` as the sender, never the body's own claim, and `_sender` resolves the run
> token. A thread that re-derives "who" from a platform-side channel id builds a *second* identity
> beside the one the kernel enforces, and the regression ledger is a catalogue of that failure …

The operator has since chosen **"one topic per agent, in a supergroup"**. So a port that does not
name this reversal will re-deviate — for the third time.

**And the two are reconcilable, narrowly.** The 2026-10-22 record does not reject *threads*; it
rejects **deriving identity from a topic id**. Its own accepted alternative is a thread *rendered*
from `messages.sender`, with identity kept in the kernel. So the binding that satisfies both:

> **Bind each topic to an `emp:<id>` at creation, kernel-side.** The adapter stores
> `topic_id → emp:<id>`; it never derives identity from the topic, only *looks up* a mapping the
> kernel minted. The topic becomes a rendering of a kernel-bound mapping, exactly as the 2026-10-22
> record permits, and the regression-ledger failure it names cannot occur.

The reviewer's R2 ruling independently reaches the same place from the security side: the
supergroup is unsafe **as a shape**, and the fix is to keep identity kernel-bound rather than
platform-derived.

**This needs a Chair-ratified AD before code.** `docs/decisions/` is for exactly this, and the
operator's two answers (2026-10-22 rejected; 2026-11-23 chose it) are a direction change, not a
typo.

## 6. What the audit could not do

- The full `tests/gateway/` suite (**2,041 files**) cannot run here: 119 collection errors without
  the `[messaging]` extra (aiohttp), and `scripts/run_tests.sh` syncs into the checkout, which is
  unusable under a read-only tree. **160 feature tests pass (exit 0)** across the ten files that
  cover this feature.
- Hermes's hosted-room subsystem (~3,800 L) was characterised but not audited line by line — it is
  not being ported, so the depth is deliberate.

## 7. Disclosure

The audit wrote gitignored build residue inside hermes-agent: 168 `__pycache__` dirs / 2,352
`.pyc`, a regenerated `hermes_agent.egg-info/`, one `.pytest-cache/`. All new, all gitignored,
**zero tracked files changed** (`git diff --stat` empty). Cleanup is `git clean -xdf` (dry-run
first) — not run, because deletion is itself a write.