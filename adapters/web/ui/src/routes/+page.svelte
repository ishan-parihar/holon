<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '$lib/api/client';
  import { bus } from '$lib/api/sse';
  import type { Deck } from '$lib/api/types';
  import MetricCard from '$lib/components/MetricCard.svelte';
  import StatusBadge from '$lib/components/StatusBadge.svelte';
  import ProgressBar from '$lib/components/ProgressBar.svelte';
  import AlertRail from '$lib/components/AlertRail.svelte';
  import DataTable from '$lib/components/DataTable.svelte';
  import ErrorBanner from '$lib/components/ErrorBanner.svelte';
  import EmptyState from '$lib/components/EmptyState.svelte';
  import Card from '$lib/components/Card.svelte';
  import { goto } from '$app/navigation';

  let deck = $state<Deck | null>(null);
  let error = $state<unknown>(null);
  let loading = $state(true);
  let invalidateTick = $state(0);

  async function load() {
    loading = true;
    error = null;
    try {
      deck = await api.deck();
    } catch (e) {
      error = e;
    } finally {
      loading = false;
    }
  }

  // Initial load + live invalidation: any typed SSE event refreshes the deck
  // (the server projection is TTL-cached, so this is cheap).
  $effect(() => {
    invalidateTick;
    load();
  });

  onMount(() => bus.on('*', (msg) => {
    const name = (msg as { name?: string }).name;
    if (name && name !== 'hello' && name !== 'resync') invalidateTick++;
  }));

  const kpis = $derived(deck?.kpis);
  const judgment = $derived(deck?.needs_judgment);

  const runCols = [
    { key: 'scope', label: 'Scope' },
    { key: 'title', label: 'Run' },
    { key: 'status', label: 'Status' },
    { key: 'duration_s', label: 'Dur', align: 'right' as const },
    { key: 'failure_class', label: 'Failure' },
    { key: 'started_at', label: 'Started' }
  ];
</script>

<div class="space-y-6">
  <header class="flex items-center justify-between">
    <div>
      <h1 class="text-xl font-semibold text-slate-900 dark:text-slate-100">Command Deck</h1>
      <p class="tnum text-xs text-slate-400">
        as of {deck?.as_of?.slice(0, 19).replace('T', ' ') ?? '—'} UTC
      </p>
    </div>
    <button class="rounded-md border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800" onclick={load}>
      Refresh
    </button>
  </header>

  {#if error}<ErrorBanner {error} onretry={load} />{/if}

  {#if judgment}
    <section>
      <h2 class="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
        Needs your judgment
      </h2>
      <div class="grid grid-cols-2 gap-3 md:grid-cols-4">
        <button class="text-left" onclick={() => goto('/objectives')}>
          <MetricCard label="Draft objectives" value={judgment.draft_objectives}
            hint="OB-* awaiting board" tone={judgment.draft_objectives ? 'warn' : 'default'} />
        </button>
        <button class="text-left" onclick={() => goto('/contracts')}>
          <MetricCard label="Permits" value={judgment.draft_or_drifted_contracts}
            hint="draft or drifted EA-*" tone={judgment.draft_or_drifted_contracts ? 'warn' : 'default'} />
        </button>
        <button class="text-left" onclick={() => goto('/runs')}>
          <MetricCard label="Escalations" value={judgment.chair_escalations}
            hint="chair_decision tasks" tone={judgment.chair_escalations ? 'bad' : 'default'} />
        </button>
        <button class="text-left" onclick={() => goto('/evolution')}>
          <MetricCard label="Guardrail breaches" value={judgment.guardrail_breaches}
            hint="quarantined patches" tone={judgment.guardrail_breaches ? 'bad' : 'default'} />
        </button>
      </div>
    </section>
  {/if}

  {#if kpis}
    <section>
      <h2 class="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Estate KPIs</h2>
      <div class="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        <MetricCard label="Active PR-*" value={kpis.active_processes} />
        <MetricCard label="Total runs" value={kpis.total_runs} />
        <MetricCard label="Success rate"
          value={kpis.success_rate == null ? 'N/A' : `${(kpis.success_rate * 100).toFixed(0)}%`}
          tone={kpis.success_rate == null ? 'default' : kpis.success_rate >= 0.8 ? 'good' : 'warn'} />
        <MetricCard label="Deterministic"
          value={kpis.deterministic_ratio == null ? 'N/A' : `${(kpis.deterministic_ratio * 100).toFixed(0)}%`} />
        <MetricCard label="Mode drift" value={kpis.mode_drift_count}
          tone={kpis.mode_drift_count ? 'warn' : 'default'} />
        <MetricCard label="Agentic evo"
          value={kpis.auto_dispatch_agentic_evo ? 'on' : 'off'}
          hint={`cap ${kpis.agentic_evo_cap?.dept_per_day ?? '—'}/dept·day`}
          tone={kpis.auto_dispatch_agentic_evo ? 'warn' : 'good'} />
      </div>
    </section>
  {/if}

  <div class="grid gap-4 xl:grid-cols-3">
    <Card>
      <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
        <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Live alerts</h3>
      </div>
      <AlertRail />
    </Card>

    <div class="space-y-4 xl:col-span-2">
      <Card>
        <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
          <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Recent runs</h3>
        </div>
        {#if deck?.recent_runs?.length}
          <DataTable columns={runCols} rows={deck.recent_runs as unknown as Record<string, unknown>[]}
            onrow={(r) => goto(`/topology/${encodeURIComponent(String(r.scope ?? 'holding'))}`)} />
        {:else}
          <div class="p-4"><EmptyState title="No runs yet" body="Runs appear here as the estate executes." /></div>
        {/if}
      </Card>

      {#if deck?.pulse}
        <Card>
          <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Service pulse</h3>
          </div>
          <pre class="max-h-64 overflow-auto p-4 text-xs text-slate-600 dark:text-slate-300">{JSON.stringify(deck.pulse, null, 2)}</pre>
        </Card>
      {/if}
    </div>
  </div>
</div>
