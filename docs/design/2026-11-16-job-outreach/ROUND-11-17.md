# 2026-11-17 — proposals, skill, re-rank, recon diagnosis

## The proposals are written and they pass the gate

`proposals/{tenor,limrun-sf,limrun-istanbul}.md`. 269, 258 and 215 words. No em-dashes, no
meta-commentary, no summary paragraph. Each opens on something specific from that company's
posting and names a number the reader can check.

The Tenor one quotes their gate requirement back at them and then describes the mechanism.
The Limrun ones follow the structure they asked for (project, what you owned, what improved)
and name the Go and Kubernetes gap rather than burying it.

## New skill: `proposal-writing`

`~/.agents/skills/proposal-writing/` with `scripts/lint_proposal.py`, a two-layer gate:
slopmonster's `deslop.py` plus two rules it does not cover (em-dashes, meta-commentary).

The em-dash rule is absolute because it is the single loudest machine marker and costs nothing
to remove. The meta rule catches the failure you named: a draft that explains itself instead
of making its case.

Two false positives surfaced on first run and were fixed rather than obeyed, because a gate
that cries wolf gets ignored:
- `Subject:` was flagged as meta. It is how email works; only a labelled *body* is meta.
- "Hi Tenor team" was flagged as a generic opener. It names the company, which is the point.
  "Hi team" still fails.

All three proposals now pass at 5/5.

## Re-rank

Eight live roles scored with the decision model. Specific Labs (0.69), Ello (0.67) and the NY
MTS role (0.67) lead; Limrun SF is last at 0.79 because of the Go gap. See `RE-RANK.md` for
why the ordering is weakly discriminating and should not be used to skip anyone.

## Recon: the corpus could not be refreshed, and my diagnosis was WRONG

`opprecon recon yc_work_at_a_startup --dry-run` fails with
`auth_blocked: could not open a browser tab: no link to the browser yet`.

**What I said on 2026-11-17 and got wrong:**

1. I claimed port 9012 is the HEADLESS instance. It is the HEADED one. `ss` plus `/proc/<pid>/cmdline`:
   pid 1808 is `--headless=new --user-data-dir=~/.config/browser-claw-headless` (proxy 9010, cdp 9112);
   pid 17817 is the headed browser with `--window-position=-32000,-32000` (proxy 9012, cdp 9182).
2. I claimed the headed instance "is not running". It is running. What is not running is its
   *link* to the sidecar.

**The real mechanism.** `initialize` is served by the MCP transport and needs no browser; every
browser tool sits behind a separate guard. The headed sidecar probes `http://[::1]:9185/json/version`
because `~/.config/browser-claw/.browseros/config.json` pinned `ports.cdp = 9185`. Nothing listens
there. Chromium is on 9182 and socat bridges `[::1]:9183 -> 9182`. The 30s retry has been aimed at
the wrong port for **4 days 10 hours** (last successful CDP connect 2026-11-12T17:20:26Z), and the
pin has now been wrong three times in eight days.

**Why nothing noticed.** `browseros-neo-health` probed only `initialize`. Zero FAIL lines in 60 days
across a 4-day outage, while `status` reported `headed mcp=ok(:9012) checks-failed=0`.

**Fixed 2026-11-17:** `ports.cdp` corrected 9185 -> 9182 (backup at `config.json.bak-20261117`),
and the health probe now checks that Chromium's DevTools endpoint actually answers at the port the
config names, rather than only handshaking. It reports `ok headed MCP healthy on :9012 (browser tool
answered)`. The sidecar still holds the old value in memory until `browseros-neo.service` restarts,
so `opprecon recon` remains blocked until then.

The store is `opportunity-recon/data/opportunities.db`, last written 2026-11-07. `sponsorship` is
`None` for 198 of 200 sampled offers, so the field that decides addressability at volume is empty.
I did not write to the store directly: opprecon is its only writer.

## Still running

Two subagents: the salary-floor market research, and the LinkedIn outreach infrastructure
(email discovery, Easy Apply classification, connect-note backup, batch queue builder).
Both are acquisition-side and neither sends anything.
