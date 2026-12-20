<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '$lib/api/client';
  import { bus } from '$lib/api/sse';
  import type { EvolutionDoc, GapFinding } from '$lib/api/types';
  import StatusBadge from '$lib/components/StatusBadge.svelte';
  import ProgressBar from '$lib/components/ProgressBar.svelte';
  import MetricCard from '$lib/components/MetricCard.svelte';
  import ErrorBanner from '$lib/components/ErrorBanner.svelte';
  import EmptyState from '$lib/components/EmptyState.svelte';
  import Card from '$lib/components/Card.svelte';
  import Drawer from '$lib/components/Drawer.svelte';

  let doc = $state<EvolutionDoc | null>(null);
  let error = $state<unknown>(null);
  let breachOpen = $state(false);
  let breachIdx = $state(0);
  let tick = $state(0);

  async function load() {
    try { doc = await api.evolution(); error = null; }
    catch (e) { error = e; }
  }
  $effect(() => { tick; load(); });
  onMount(() => bus.on('*', () => tick++));

  const breaches = $derived(doc?.guardrail_breaches?.breaches ?? []);
  const selectedBreach = $derived(breaches[breachIdx] ?? null);

  function nopsFor(scope: string, key: string): number {
    const s = doc?.nops?.scopes?.find((x) => x.scope === scope);
    const v = (s?.counters as Record<string, { ops_since_review?: number }> | undefined)?.[key];
    return typeof v?.ops_since_review === 'number' ? v.ops_since_review : 0;
  }
  function threshold(key: string): number {
    return doc?.nops?.thresholds?.[key] ?? 0;
  }
  function tiersFor(scope: string): [string, number, number][] {
    return [
      ['emp', nopsFor(scope, 'emp'), threshold('emp_every_ops')],
      ['hod', nopsFor(scope, 'hod'), threshold('hod_every_ops')],
      ['ceo', nopsFor(scope, 'ceo'), threshold('ceo_every_ops')]
    ];
  }
</script>

<div class="space-y-4">
  <header>
    <h1 class="text-xl font-semibold text-slate-900 dark:text-slate-100">Evolution, QA &amp; Safety</h1>
    <p class="tnum text-xs text-slate-400">as of {doc?.as_of?.slice(0, 19).replace('T', ' ') ?? '—'}</p>
  </header>

  {#if error}<ErrorBanner {error} onretry={load} />{/if}

  {#if doc}
    <section>
      <h2 class="mb-2 text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">N-ops cadence</h2>
      <div class="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {#each doc.nops?.scopes ?? [] as s}
          <Card>
            <div class="p-3">
              <div class="tnum text-xs font-medium text-slate-700 dark:text-slate-200">{s.scope}</div>
              <div class="mt-2 space-y-1.5">
                {#each tiersFor(s.scope) as [tier, used, cap]}
                  <div>
                    <div class="tnum mb-0.5 flex justify-between text-[10px] text-slate-400">
                      <span>{tier}</span><span>{used}/{cap || '—'}</span>
                    </div>
                    <ProgressBar pct={cap ? (used / cap) * 100 : null} />
                  </div>
                {/each}
              </div>
            </div>
          </Card>
        {/each}
      </div>
      <div class="mt-2 flex items-center gap-4 text-xs text-slate-500">
        <span>
          auto-dispatch agentic evo:
          <StatusBadge severity={doc.nops?.auto_dispatch_agentic_evo ? 'warn' : 'ok'} />
        </span>
        <span class="tnum">caps {doc.nops?.max_agentic_evo_per_day_dept ?? '—'}/dept·day · {doc.nops?.max_agentic_evo_per_day_ceo ?? '—'}/ceo·day</span>
      </div>
    </section>

    <div class="grid gap-4 xl:grid-cols-2">
      <Card>
        <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
          <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
            Missing-process proposals ({doc.missing_process_proposals?.count ?? 0})
          </h3>
        </div>
        <div class="divide-y divide-slate-100 dark:divide-slate-800">
          {#each doc.missing_process_proposals?.proposals ?? [] as p, i (i)}
            <div class="px-4 py-2.5 text-xs">
              <span class="tnum font-medium text-slate-700 dark:text-slate-200">{p.scope}</span>
              <pre class="tnum mt-1 max-h-32 overflow-auto whitespace-pre-wrap text-[11px] text-slate-500">{JSON.stringify(p.proposal, null, 2)}</pre>
            </div>
          {:else}
            <div class="p-4"><EmptyState title="None" body="Intake found no missing processes." /></div>
          {/each}
        </div>
      </Card>

      <div class="space-y-4">
        <Card>
          <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              Guardrail breaches ({doc.guardrail_breaches?.count ?? 0})
            </h3>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800">
            {#each breaches as b, i (b.id)}
              <button class="flex w-full items-center justify-between px-4 py-2 text-left text-xs hover:bg-slate-50 dark:hover:bg-slate-800/50"
                onclick={() => { breachIdx = i; breachOpen = true; }}>
                <span class="truncate text-slate-700 dark:text-slate-200">{b.title}</span>
                <span class="tnum ml-2 shrink-0 text-slate-400">{b.ts?.slice(0, 10)}</span>
              </button>
            {:else}
              <div class="p-4 text-xs text-slate-400">No quarantined breaches.</div>
            {/each}
          </div>
        </Card>

        <Card>
          <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Mode drift &amp; crystallization</h3>
          </div>
          <div class="space-y-3 p-4">
            {#each doc.crystallization?.mode_drift ?? [] as d}
              <div class="text-xs">
                <StatusBadge severity="warn" />
                <span class="tnum ml-2 font-medium">{d.entity_id}</span>
                <div class="mt-0.5 text-slate-500">{d.message}</div>
              </div>
            {:else}
              <div class="text-xs text-slate-400">No mode drift observed.</div>
            {/each}
            {#if doc.crystallization?.error}<div class="text-xs text-rose-500">{doc.crystallization.error}</div>{/if}
          </div>
        </Card>

        <Card>
          <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Approval triage</h3>
          </div>
          <div class="p-4 text-xs">
            {#if doc.approval_triage}
              <div class="tnum mb-2 text-slate-500">
                {doc.approval_triage.total_items ?? '—'} items · {doc.approval_triage.generated_at ?? ''}
              </div>
              {#each Object.entries(doc.approval_triage.by_class ?? {}) as [k, v]}
                <div class="tnum mb-1 flex items-center gap-2">
                  <span class="w-28 truncate text-slate-500">{k}</span>
                  <div class="h-1.5 flex-1 rounded bg-slate-200 dark:bg-slate-800">
                    <div class="h-full rounded bg-sky-500" style="width: {Math.min(100, (Number(v) / Math.max(1, doc.approval_triage?.total_items ?? 1)) * 100)}%"></div>
                  </div>
                  <span class="w-10 text-right">{v}</span>
                </div>
              {/each}
            {:else}
              <div class="text-slate-400">No triage manifest.</div>
            {/if}
          </div>
        </Card>
      </div>
    </div>
  {/if}

  <Drawer bind:open={breachOpen} title={selectedBreach?.title ?? 'Guardrail breach'}>
    {#if selectedBreach}
      <div class="space-y-4 text-xs">
        <div class="flex items-center gap-2">
          <StatusBadge severity={selectedBreach.severity} />
          <span class="tnum text-slate-400">{selectedBreach.scope} · {selectedBreach.ts}</span>
        </div>
        <div class="text-slate-600 dark:text-slate-300">{selectedBreach.detail}</div>
        {#if selectedBreach.extra?.patch_preview}
          <div>
            <h4 class="mb-1 font-semibold uppercase tracking-wider text-slate-500">Quarantined patch (read-only preview)</h4>
            <pre class="max-h-96 overflow-auto rounded-lg bg-slate-950 p-3 text-[11px] text-slate-300">{String(selectedBreach.extra.patch_preview)}</pre>
          </div>
        {/if}
      </div>
    {/if}
  </Drawer>
</div>
