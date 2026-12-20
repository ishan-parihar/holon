<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '$lib/api/client';
  import { bus } from '$lib/api/sse';
  import type { TopologyDoc } from '$lib/api/types';
  import StatusBadge from '$lib/components/StatusBadge.svelte';
  import ProgressBar from '$lib/components/ProgressBar.svelte';
  import ErrorBanner from '$lib/components/ErrorBanner.svelte';
  import EmptyState from '$lib/components/EmptyState.svelte';
  import Card from '$lib/components/Card.svelte';
  import DataTable from '$lib/components/DataTable.svelte';
  import { goto } from '$app/navigation';

  let doc = $state<TopologyDoc | null>(null);
  let error = $state<unknown>(null);
  let group = $state('');
  let tick = $state(0);

  async function load() {
    try { doc = await api.topology(); error = null; }
    catch (e) { error = e; }
  }
  $effect(() => { tick; load(); });
  onMount(() => bus.on('*', () => tick++));

  const groups = $derived([...new Set((doc?.repos ?? []).map((r) => r.group))].sort());
  const rows = $derived((doc?.repos ?? []).filter((r) => !group || r.group === group));

  function pct(v?: number | null) { return v == null ? null : v * 100; }
  function fmtBytes(n?: number) {
    if (n == null) return '—';
    if (n > 1e6) return `${(n / 1e6).toFixed(1)} MB`;
    if (n > 1e3) return `${(n / 1e3).toFixed(0)} KB`;
    return `${n} B`;
  }
</script>

<div class="space-y-4">
  <header class="flex flex-wrap items-center justify-between gap-3">
    <div>
      <h1 class="text-xl font-semibold text-slate-900 dark:text-slate-100">Ventures &amp; Departments</h1>
      <p class="tnum text-xs text-slate-400">{rows.length} repos{doc?.as_of ? ` · ${doc.as_of.slice(0, 19).replace('T', ' ')}Z` : ''}</p>
    </div>
    <select bind:value={group}
      class="rounded-md border border-slate-300 bg-white px-2 py-1 text-sm dark:border-slate-700 dark:bg-slate-900">
      <option value="">all groups</option>
      {#each groups as g}<option value={g}>{g}</option>{/each}
    </select>
  </header>

  {#if error}<ErrorBanner {error} onretry={load} />{/if}

  {#if doc}
    {#if rows.length === 0}
      <EmptyState title="No repos" body="Topology registry is empty." />
    {/if}
    <Card>
      <div class="overflow-x-auto">
        <table class="w-full text-sm">
          <thead>
            <tr class="border-b border-slate-200 text-left text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:border-slate-800 dark:text-slate-400">
              <th class="px-3 py-2">Repo</th>
              <th class="px-3 py-2">Git</th>
              <th class="px-3 py-2 text-right">Shard</th>
              <th class="px-3 py-2 text-right">PR-* act</th>
              <th class="px-3 py-2 text-right">Runs</th>
              <th class="px-3 py-2 text-right">Success</th>
              <th class="px-3 py-2 text-right">Deterministic</th>
              <th class="px-3 py-2 text-right">Drift</th>
              <th class="px-3 py-2 text-right">Lint E/W</th>
            </tr>
          </thead>
          <tbody>
            {#each rows as r}
              <tr class="cursor-pointer border-b border-slate-100 last:border-0 hover:bg-slate-50 dark:border-slate-800/60 dark:hover:bg-slate-800/40"
                onclick={() => goto(`/topology/${encodeURIComponent(r.scope)}`)}>
                <td class="px-3 py-2">
                  <div class="font-medium text-slate-800 dark:text-slate-200">{r.name}</div>
                  <div class="tnum text-[10px] text-slate-400">{r.group} · {r.scope}</div>
                </td>
                <td class="px-3 py-2">
                  {#if r.is_git}
                    <span class="tnum text-xs {r.dirty ? 'text-amber-600 dark:text-amber-400' : 'text-emerald-600 dark:text-emerald-400'}">
                      {r.dirty ? `dirty ×${r.dirty_count ?? ''}` : 'clean'}
                    </span>
                  {:else}
                    <span class="text-xs text-slate-400">—</span>
                  {/if}
                </td>
                <td class="px-3 py-2 text-right tnum text-xs">{fmtBytes(r.shard?.db_bytes)}</td>
                <td class="px-3 py-2 text-right tnum text-xs">
                  {r.shard?.processes_active ?? '—'}/{r.shard?.processes_total ?? '—'}
                </td>
                <td class="px-3 py-2 text-right tnum text-xs">{r.shard?.runs ?? '—'}</td>
                <td class="px-3 py-2 text-right tnum text-xs">
                  {pct(r.shard?.success_rate) == null ? 'N/A' : `${pct(r.shard?.success_rate)!.toFixed(0)}%`}
                </td>
                <td class="px-3 py-2 text-right">
                  {#if r.shard}
                    <div class="ml-auto w-16"><ProgressBar pct={pct((r.shard as {deterministic_ratio?: number}).deterministic_ratio)} /></div>
                  {:else}—{/if}
                </td>
                <td class="px-3 py-2 text-right tnum text-xs {r.shard?.mode_drift ? 'text-amber-600 dark:text-amber-400' : ''}">
                  {r.shard?.mode_drift ?? 0}
                </td>
                <td class="px-3 py-2 text-right tnum text-xs">
                  <span class="text-rose-600 dark:text-rose-400">{r.lint?.errors ?? 0}</span>
                  <span class="text-slate-400">/</span>
                  <span class="text-amber-600 dark:text-amber-400">{r.lint?.warnings ?? 0}</span>
                </td>
              </tr>
            {/each}
          </tbody>
        </table>
      </div>
    </Card>
  {/if}
</div>
