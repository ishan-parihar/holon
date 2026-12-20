<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '$lib/api/client';
  import { bus } from '$lib/api/sse';
  import type { RunsDoc, RunRow } from '$lib/api/types';
  import StatusBadge from '$lib/components/StatusBadge.svelte';
  import ErrorBanner from '$lib/components/ErrorBanner.svelte';
  import EmptyState from '$lib/components/EmptyState.svelte';
  import Card from '$lib/components/Card.svelte';

  let kind = $state<'runs' | 'sessions' | 'events'>('runs');
  let scope = $state('');
  let doc = $state<RunsDoc | null>(null);
  let error = $state<unknown>(null);
  let loading = $state(true);
  let tick = $state(0);

  async function load() {
    loading = true;
    try {
      doc = await api.runs({ kind: kind === 'runs' ? undefined : kind, scope: scope || undefined, limit: 100 });
      error = null;
    } catch (e) { error = e; }
    finally { loading = false; }
  }

  $effect(() => { kind; scope; tick; load(); });
  onMount(() => bus.on('run', () => tick++));

  function fmtDur(s?: number | null) {
    if (s == null) return '—';
    if (s < 60) return `${s.toFixed(1)}s`;
    return `${Math.floor(s / 60)}m${Math.round(s % 60)}s`;
  }
  function fmtTs(ts?: string) {
    return ts ? ts.slice(5, 19).replace('T', ' ') : '—';
  }
</script>

<div class="space-y-4">
  <header class="flex flex-wrap items-center justify-between gap-3">
    <div>
      <h1 class="text-xl font-semibold text-slate-900 dark:text-slate-100">Runs, Sessions &amp; Events</h1>
      <p class="tnum text-xs text-slate-400">{doc?.runs.length ?? 0} rows{loading ? ' · loading…' : ''}</p>
    </div>
    <div class="flex items-center gap-2">
      <div class="flex rounded-lg border border-slate-300 dark:border-slate-700">
        {#each [['runs', 'Runs'], ['sessions', 'Sessions'], ['events', 'Events']] as [k, label]}
          <button
            class="px-3 py-1 text-xs {kind === k ? 'bg-slate-200 font-medium dark:bg-slate-800' : 'text-slate-500 hover:bg-slate-50 dark:hover:bg-slate-800/50'}"
            onclick={() => (kind = k as typeof kind)}>{label}</button>
        {/each}
      </div>
      <input bind:value={scope} placeholder="scope filter"
        class="w-36 rounded-md border border-slate-300 bg-white px-2 py-1 text-xs dark:border-slate-700 dark:bg-slate-900" />
    </div>
  </header>

  {#if error}<ErrorBanner {error} onretry={load} />{/if}

  <Card>
    {#if kind === 'runs'}
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b border-slate-200 text-left text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <th class="px-3 py-2">Run</th><th class="px-3 py-2">Scope</th><th class="px-3 py-2">Status</th>
              <th class="px-3 py-2 text-right">Dur</th><th class="px-3 py-2 text-right">Tokens</th>
              <th class="px-3 py-2">Lane</th><th class="px-3 py-2">Failure</th><th class="px-3 py-2">Started</th>
            </tr>
          </thead>
          <tbody>
            {#each doc?.runs ?? [] as r (r.id)}
              <tr class="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                <td class="px-3 py-2 tnum text-xs">{r.id}</td>
                <td class="px-3 py-2 tnum text-xs text-slate-500">{r.scope ?? r.project_ref ?? '—'}</td>
                <td class="px-3 py-2"><StatusBadge severity={r.status === 'succeeded' ? 'ok' : r.status === 'failed' ? 'bad' : 'warn'} /></td>
                <td class="px-3 py-2 text-right tnum text-xs">{fmtDur(r.duration_s)}</td>
                <td class="px-3 py-2 text-right tnum text-xs">{(r.tokens_in ?? 0) + (r.tokens_out ?? 0) || '—'}</td>
                <td class="px-3 py-2 tnum text-xs text-slate-500">{r.lane ?? '—'}</td>
                <td class="px-3 py-2 text-xs text-rose-500">{r.failure_class ?? ''}</td>
                <td class="px-3 py-2 tnum text-xs text-slate-400">{fmtTs(r.started_at)}</td>
              </tr>
            {:else}
              <tr><td colspan="8" class="px-3 py-8"><EmptyState title="No runs" body="No runs match the filter." /></td></tr>
            {/each}
          </tbody>
        </table>
      </div>
    {:else if kind === 'sessions'}
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b border-slate-200 text-left text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <th class="px-3 py-2">Session</th><th class="px-3 py-2">Driver</th><th class="px-3 py-2">Altitude</th>
              <th class="px-3 py-2 text-right">Brief</th><th class="px-3 py-2">Breaches</th><th class="px-3 py-2">Started</th>
            </tr>
          </thead>
          <tbody>
            {#each doc?.runs ?? [] as r (r.session_id ?? r.id)}
              <tr class="border-b border-slate-100 last:border-0 dark:border-slate-800/60">
                <td class="px-3 py-2 tnum text-xs">{r.session_id ?? r.id}</td>
                <td class="px-3 py-2 text-xs">{r.driver ?? '—'}</td>
                <td class="px-3 py-2 tnum text-xs text-slate-500">{r.altitude ?? '—'}</td>
                <td class="px-3 py-2 text-right tnum text-xs">{r.brief_chars ?? '—'}</td>
                <td class="px-3 py-2 tnum text-xs {(r.guardrail_breaches as unknown[])?.length ? 'text-rose-500' : 'text-slate-400'}">
                  {(r.guardrail_breaches as unknown[])?.length ?? 0}
                </td>
                <td class="px-3 py-2 tnum text-xs text-slate-400">{fmtTs(r.started_at)}</td>
              </tr>
            {:else}
              <tr><td colspan="6" class="px-3 py-8"><EmptyState title="No sessions" body="No `holon enter` sessions logged." /></td></tr>
            {/each}
          </tbody>
        </table>
      </div>
    {:else}
      <div class="max-h-[32rem] space-y-1 overflow-y-auto p-3 tnum text-[11px]">
        {#each doc?.runs ?? [] as r (r.seq ?? r.id)}
          <div class="flex gap-3 rounded px-2 py-1 hover:bg-slate-50 dark:hover:bg-slate-800/50">
            <span class="w-14 shrink-0 text-slate-400">#{r.seq ?? '—'}</span>
            <span class="w-24 shrink-0 text-sky-600 dark:text-sky-400">{r.actor ?? '—'}</span>
            <span class="w-40 shrink-0 truncate text-slate-500">{r.entity_id ?? r.entity ?? ''}</span>
            <span class="truncate text-slate-600 dark:text-slate-300">{r.note ?? r.title ?? ''}</span>
            <span class="ml-auto shrink-0 text-slate-300 dark:text-slate-600">{(r.hash ?? '').slice(0, 8)}</span>
          </div>
        {:else}
          <EmptyState title="No events" body="No hash-chained events in scope." />
        {/each}
      </div>
    {/if}
  </Card>
</div>
