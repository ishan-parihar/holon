# Decision brief: what is blocked, and what each choice costs

**2026-11-18.** Since the last report, two of the blockers are resolved. The rest need a call.

## Resolved since the last report

1. **The bylaws sync ran. All four capabilities are now registered with the OS.**
   `holon bylaws sync` returned `{units: 32, services: 64}`. `cap graph` shows offer-desk (3 svc),
   outreach-ops (6), addressability (1), posting-liveness (1), and `cap fetch offer-desk` works
   where it previously failed with "no unit offer-desk".
   The cause was not a permanent skew: `0032_repair_stage.sql` (a migration that widens the task
   stage vocabulary to add `repair`) was applied to the instance today at 00:23 UTC from a working
   tree that briefly held the file. Its sha256 matches the recorded checksum exactly, so the code
   and the database now agree. No data was harmed.

2. **`holon-liveness.timer` is adopted.** It is now visible in `adopted_automations` with dept
   `career-pipeline`, cadence "daily 06:30". The OS can finally see the one timer doing liveness.

## Decision 1: how the daily apply digest should send

**Situation.** `daily-apply-digest` builds the day's pipeline digest and emails it to you via
`gog gmail send`. It runs inside the kernel's isolation boundary as the agent user
(`holon-agent-…`). That user cannot traverse `~/go` (an explicit `---` ACL, set when the Go
toolchain was installed on 2026-09-04), so `gog` is unreachable and the job has failed 12 of 12
runs. The digest is a **self-notification** to you, not outreach. It is not the send path that the
outreach veto protects.

**Why this is yours to decide.** The fix is either granting the agent user execute on a
mail-sending binary (a real capability grant: the agent could then email anyone as you) or moving
the digest out of the isolation boundary. I will not weaken a deliberate ACL on my own judgment.

| option | what happens | cost |
|---|---|---|
| **A. Grant the agent `gog` execute** | One `setfacl` + add gog to `[isolation] reads` and `[scope] commands`. Digest works tomorrow. | The agent user can send Gmail as you. Broad, hard to scope to one recipient. |
| **B. Run the digest as you via a systemd user timer** (recommended) | A `daily-apply-digest.timer` runs the script as ishanp, outside the isolation boundary, exactly like `holon-liveness.timer`. gog stays agent-inaccessible. | One new unit; the digest no longer runs through the kernel's scheduler. |
| **C. Make the digest write to a file, not email** | `--write` mode; you read it from disk or a Notion mirror. | You lose the email notification. |

## Decision 2: the inbox scanner needs a Google token only you can create

**Situation.** `inbox-scanner-daily` reads your Gmail and classifies inbound: recruiter replies,
bounces, LinkedIn job alerts. It logs them to the KB so the pipeline knows a reply arrived. It has
failed 24 of 24 runs because the agent user has no Google OAuth token
(`/var/lib/holon-agent-…/google_auth/tokens/` does not exist). Only you can create one: it is a
browser sign-in.

| option | what happens | cost |
|---|---|---|
| **A. Create the token** (recommended) | A 5-minute browser sign-in, once. The scanner runs and inbound replies start landing in the KB. | One OAuth grant to the agent identity. |
| **B. Leave it dead** | Nothing reads your inbox. Recruiter replies are invisible to the pipeline. | You will miss replies; the "0 offers" problem stays partly dark. |

## Decision 3: which store is authoritative (recon vs the career KB)

**Situation.** Two stores hold job opportunities and they barely overlap:

| store | rows | in both |
|---|---|---|
| `opportunity-recon` (opportunities.db) | 977 | 44 |
| career KB (kb/items/*.md) | 571 | |

933 recon opportunities never became KB items; 509 KB items are not in recon. `feed_bridge.py` can
promote recon rows into the KB (now fixed and working: it correctly dedups 53 rows), but nothing
runs it on a schedule, and the two stores score the same job differently on 48 of 65 shared rows.

| option | what happens | cost |
|---|---|---|
| **A. Recon is authoritative; KB is a working view** (recommended) | A scheduled feed_bridge promotes recon rows into the KB; the KB holds pipeline state (drafts, status, liveness). One writer each, clear seam. | The KB's 509 non-recon items need a decision: keep as manually-added, or drop. |
| **B. KB is authoritative; recon is a supplier** | Similar, but recon rows only enter the KB when a human picks them. | Slower; 933 rows stay invisible. |
| **C. Leave split** | Nothing changes. | The pipeline keeps working on 571 items while 977 sit unused. |

My recommendation: **A** for all three (digest via systemd timer, create the token, recon
authoritative). Say the word and I will implement.
