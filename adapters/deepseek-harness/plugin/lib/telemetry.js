/**
 * Run telemetry for the kernel's `runs` row.
 *
 * The kernel measures `duration_s` itself (its wall clock around this process); what only
 * the harness can know is HOW MANY tool calls the body made and HOW MANY tokens the model
 * burned. Both are written to `<run>/usage.json` — the file the kernel already prefers over
 * any envelope claim — so a run that is killed mid-flight still leaves its last measured
 * state on disk rather than zeroes.
 *
 * Tool calls are counted in-process by the posture guard's hook, which sees every tool
 * execution including subagent ones. Tokens come from the harness's own session projection
 * cache (`$DSH_HOME/storages/session_projcache/sessions/*.json`): the projection whose
 * `workingDirectory` is this run's directory carries `tokenUsage.totals`, refreshed live.
 * Nothing here is guessed: a field the harness has not measured is simply absent.
 */

import { existsSync, readdirSync, readFileSync, statSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

let toolCalls = 0;
let guardBlocks = 0;
const guardReasons = new Map();
let sessionFile = null;
let lastScanAt = 0;
// The projection does not exist at plugin apply() time — the harness writes it once the
// session actually starts — so a one-shot "searched" latch here latched NULL forever and
// every run recorded tool_calls with tokens_in/tokens_out absent. The scan now retries
// until a file is found, throttled so a tool-call storm cannot readdir the sessions dir
// on every call.
const RESCAN_MS = 1500;

function readJson(path) {
  try {
    return JSON.parse(readFileSync(path, 'utf8'));
  } catch {
    return null;
  }
}

/** This run's session projection file, found once it exists (the scan retries — see above). One `dsh` process is one run, and the
 * projection records the process's working directory — the run dir when the stage has no
 * workdir of its own, the task's workdir when it does — so the match is on `process.cwd()`,
 * with the run dir as the fallback spelling of the same fact. */
function findSessionFile(run) {
  if (sessionFile) return sessionFile;
  const now = Date.now();
  if (now - lastScanAt < RESCAN_MS) return null;
  lastScanAt = now;
  const home = process.env.DSH_HOME;
  const dir = home ? join(home, 'storages', 'session_projcache', 'sessions') : '';
  if (!dir || !existsSync(dir)) return null;
  const cwd = process.cwd();
  const wanted = new Set([cwd, run.dir].filter(Boolean));
  // Concurrent runs can share a workdir, so workingDirectory alone is not an identity:
  // a candidate that names this run id in its own record wins; otherwise the newest
  // projection for the directory is the best available answer.
  let best = null;
  let bestMtime = 0;
  let named = null;
  try {
    for (const name of readdirSync(dir)) {
      if (!name.endsWith('.json')) continue;
      const path = join(dir, name);
      const doc = readJson(path);
      const wd = doc?.record?.rows?.workingDirectory?.val;
      if (!wanted.has(wd)) continue;
      let mtime = 0;
      try {
        mtime = statSync(path).mtimeMs;
      } catch {
        /* a file that vanished mid-scan is simply not the one */
      }
      if (mtime > bestMtime) {
        bestMtime = mtime;
        best = path;
      }
      if (run.runId && named === null) {
        try {
          if (readFileSync(path, 'utf8').includes(run.runId)) named = path;
        } catch {
          /* unreadable mid-scan: the mtime candidate still stands */
        }
      }
    }
  } catch {
    return null;
  }
  sessionFile = named || best;
  return sessionFile;
}

/** Tokens the model burned this run, from the harness's own projection — or nulls. */
export function tokenUsage(run) {
  const path = findSessionFile(run);
  if (!path) return { tokens_in: null, tokens_out: null };
  const totals = readJson(path)?.record?.rows?.tokenUsage?.val?.totals;
  if (!totals || typeof totals !== 'object') return { tokens_in: null, tokens_out: null };
  const num = (v) => (Number.isFinite(v) ? v : 0);
  return {
    // input = what was not served from cache plus both cache legs; the kernel's own
    // convention (usage_of) adds cache reads to input the same way.
    tokens_in: num(totals.uncachedInputTokens) + num(totals.cacheReadTokens)
      + num(totals.cacheWriteTokens),
    tokens_out: num(totals.outputTokens),
  };
}

/** The usage record the kernel reads: measured fields only, never invented zeroes. */
export function usage(run) {
  if (!run || !run.inRun || !run.dir) return null;
  const out = { tool_calls: toolCalls, ...tokenUsage(run) };
  if (guardBlocks > 0) {
    out.guard_blocks = guardBlocks;
    out.guard_block_top = [...guardReasons.entries()]
      .sort((a, b) => b[1] - a[1]).slice(0, 3)
      .map(([reason, count]) => ({ reason, count }));
  }
  for (const k of Object.keys(out)) if (out[k] === null) delete out[k];
  return out;
}

/** One policy denial, seen by the posture guard. Counted and re-published like a tool
 * call — the run's struggle telemetry is the denials it kept hitting, not just the
 * calls it made. */
export function noteGuardBlock(run, reason) {
  guardBlocks += 1;
  const key = String(reason ?? '?').slice(0, 120);
  guardReasons.set(key, (guardReasons.get(key) ?? 0) + 1);
  writeUsage(run);
}

/** Persist the current measurement where the kernel looks for it. Best-effort: telemetry
 * must never be the reason a run fails, so every error is swallowed. */
export function writeUsage(run) {
  const u = usage(run);
  if (!u || !run.dir) return;
  try {
    writeFileSync(join(run.dir, 'usage.json'), JSON.stringify(u), 'utf8');
  } catch {
    /* the run dir is the kernel's; a refused write costs telemetry, not the run */
  }
}

/** One tool execution, seen by the posture guard. Counts and re-publishes. */
export function noteToolCall(run) {
  toolCalls += 1;
  writeUsage(run);
}

/** Last-chance flush: a body that made no tool call after its session projection appeared
 * would otherwise leave usage.json at its apply()-time (tokenless) state. `exit` is the
 * last synchronous moment; the write is the same best-effort path as always. */
export function flushOnExit(run) {
  if (!run) return;
  process.on('exit', () => writeUsage(run));
}
