<script lang="ts">
  import { onMount } from 'svelte';
  import { api } from '$lib/api/client';
  import { bus } from '$lib/api/sse';
  import type { PluginPaneDoc, PluginsDoc, PluginRow } from '$lib/api/types';
  import StatusBadge from '$lib/components/StatusBadge.svelte';
  import MetricCard from '$lib/components/MetricCard.svelte';
  import ErrorBanner from '$lib/components/ErrorBanner.svelte';
  import EmptyState from '$lib/components/EmptyState.svelte';
  import Card from '$lib/components/Card.svelte';
  import DataTable from '$lib/components/DataTable.svelte';
  import type { Column } from '$lib/components/DataTable.svelte';

  let doc = $state<PluginsDoc | null>(null);
  let paneDoc = $state<PluginPaneDoc | null>(null);
  let error = $state<unknown>(null);
  let paneError = $state<unknown>(null);
  let selPlugin = $state('');
  let selPane = $state('');
  let tick = $state(0);

  async function load() {
    try {
      doc = await api.plugins();
      error = null;
      const plugins = doc.plugins ?? [];
      if (!plugins.some((p) => p.id === selPlugin)) {
        selPlugin = (plugins.find((p) => p.panes.length > 0) ?? plugins[0])?.id ?? '';
      }
      const p = plugins.find((x) => x.id === selPlugin);
      if (p && !p.panes.some((x) => x.id === selPane)) {
        selPane = p.panes.find((x) => x.available)?.id ?? p.panes[0]?.id ?? '';
      }
      await loadPane();
    } catch (e) { error = e; }
  }

  async function loadPane() {
    paneDoc = null; paneError = null;
    const p = (doc?.plugins ?? []).find((x) => x.id === selPlugin);
    const pane = p?.panes.find((x) => x.id === selPane);
    if (!p || !pane) return;
    try { paneDoc = await api.pluginPane(p.id, pane.id); }
    catch (e) { paneError = e; }
  }

  $effect(() => { tick; load(); });
  onMount(() => bus.on('*', () => tick++));

  const plugin = $derived((doc?.plugins ?? []).find((p) => p.id === selPlugin) ?? null);
  const pane = $derived(plugin?.panes.find((x) => x.id === selPane) ?? null);

  interface MetricItem { label: string; value: string | number; unit?: string; hint?: string }
  const metrics = $derived.by(() => {
    const d = paneDoc?.data as { items?: MetricItem[] } | null | undefined;
    return Array.isArray(d?.items) ? d.items : [];
  });
  const tableData = $derived.by(() => {
    const d = paneDoc?.data as { columns?: string[]; rows?: Record<string, unknown>[] } | null | undefined;
    return { columns: d?.columns ?? [], rows: d?.rows ?? [] };
  });
  const tableColumns = $derived<Column[]>(
    tableData.columns.map((c) => ({ key: c, label: c })));
  const mdText = $derived.by(() => {
    const d = paneDoc?.data as { text?: string } | null | undefined;
    return typeof d?.text === 'string' ? d.text : '';
  });
  const jsonText = $derived.by(() => {
    const d = paneDoc?.data as { value?: unknown } | null | undefined;
    return paneDoc?.data != null ? JSON.stringify(d && 'value' in d ? d.value : paneDoc.data, null, 2) : '';
  });

  function fmtValue(v: unknown): string {
    if (v === null || v === undefined) return '—';
    if (typeof v === 'number') return Number.isInteger(v) ? String(v) : v.toFixed(2);
    return String(v);
  }

  function pickPlugin(p: PluginRow) {
    selPlugin = p.id;
    selPane = p.panes.find((x) => x.available)?.id ?? p.panes[0]?.id ?? '';
    tick++;
  }
  function pickPane(id: string) {
    selPane = id;
    loadPane();
  }
</script>

<div class="space-y-4">
  <header class="flex items-start justify-between gap-4">
    <div>
      <h1 class="text-xl font-semibold text-slate-900 dark:text-slate-100">Plugin panes</h1>
      <p class="tnum text-xs text-slate-400">
        read-only declarative surfaces · {(doc?.plugins ?? []).length} plugin{(doc?.plugins ?? []).length === 1 ? '' : 's'} installed
      </p>
    </div>
    <button
      class="rounded-lg border border-slate-300 px-3 py-1.5 text-xs text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
      onclick={() => { tick++; }}>Refresh</button>
  </header>

  {#if error}<ErrorBanner {error} onretry={load} />{/if}

  {#if doc}
    {#if doc.plugins.length === 0}
      <EmptyState
        title="No plugins installed"
        body="Plugins live in $HOLON_HOME/plugins/<id>/ with a holon.plugin.toml manifest. Install one with `holon plugin install`, then declare read-only panes — see the pane format below." />
      <PaneFormatCard />
    {:else}
      <div class="grid gap-4 lg:grid-cols-[260px_1fr]">
        <Card>
          <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Plugins</h3>
          </div>
          <ul class="divide-y divide-slate-100 dark:divide-slate-800">
            {#each doc.plugins as p (p.id)}
              <li>
                <button
                  class="flex w-full items-center justify-between gap-2 px-4 py-2.5 text-left text-xs hover:bg-slate-50 dark:hover:bg-slate-800/50 {selPlugin === p.id ? 'bg-slate-100 dark:bg-slate-800' : ''}"
                  onclick={() => pickPlugin(p)}>
                  <span class="min-w-0">
                    <span class="tnum block truncate font-medium text-slate-700 dark:text-slate-200">{p.id}</span>
                    <span class="tnum block text-[10px] text-slate-400">{p.version ?? '—'} · {p.kind ?? 'plugin'} · {p.panes.length} pane{p.panes.length === 1 ? '' : 's'}</span>
                  </span>
                  {#if !p.ok}<StatusBadge severity="bad" />{/if}
                </button>
              </li>
            {/each}
          </ul>
        </Card>

        <div class="space-y-4">
          {#if plugin}
            {#if plugin.panes.length === 0}
              <Card>
                <div class="p-4">
                  <EmptyState
                    title="{plugin.id} declares no panes"
                    body="Add read-only [[panes]] tables to its holon.plugin.toml — each pane reads a jailed state file and renders as metrics, table, markdown or json. Nothing executable is ever shipped to the console." />
                </div>
              </Card>
              <PaneFormatCard />
            {:else}
              <div class="flex flex-wrap gap-1.5">
                {#each plugin.panes as pn (pn.id)}
                  <button
                    class="rounded-lg border px-3 py-1.5 text-xs transition-colors
                      {selPane === pn.id
                        ? 'border-sky-500 bg-sky-50 font-medium text-sky-700 dark:border-sky-600 dark:bg-sky-950/40 dark:text-sky-300'
                        : 'border-slate-300 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-400 dark:hover:bg-slate-800'}"
                    onclick={() => pickPane(pn.id)}>
                    {pn.title}
                    <span class="tnum ml-1.5 text-[10px] opacity-60">{pn.kind}</span>
                    {#if !pn.available}<span class="ml-1 text-amber-500" title="source not generated yet">○</span>{/if}
                  </button>
                {/each}
              </div>

              {#if paneError}<ErrorBanner error={paneError} onretry={loadPane} />{/if}

              {#if paneDoc}
                {#if !paneDoc.available}
                  <Card><div class="p-4">
                    <EmptyState title="Pane not available" body={paneDoc.reason ?? 'The declared source has not been generated yet.'} />
                  </div></Card>
                {:else if paneDoc.error}
                  <Card><div class="p-4">
                    <ErrorBanner error={new Error(paneDoc.error)} />
                  </div></Card>
                {:else}
                  <Card>
                    <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
                      <h3 class="text-sm font-medium text-slate-800 dark:text-slate-100">
                        {paneDoc.pane.title}
                        <span class="tnum ml-2 text-[10px] font-normal text-slate-400">
                          {paneDoc.pane.kind} · source: {paneDoc.pane.source_kind}
                        </span>
                      </h3>
                    </div>
                    <div class="p-4">
                      {#if paneDoc.pane.kind === 'metrics'}
                        <div class="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
                          {#each metrics as m, i (i)}
                            <MetricCard label={m.label} value={fmtValue(m.value)} hint={m.unit ? `${m.unit}${m.hint ? ` · ${m.hint}` : ''}` : m.hint} />
                          {:else}
                            <EmptyState title="No metrics" body="The source parsed but contained no metric items." />
                          {/each}
                        </div>
                      {:else if paneDoc.pane.kind === 'table'}
                        <DataTable columns={tableColumns} rows={tableData.rows} empty="No rows." />
                      {:else if paneDoc.pane.kind === 'markdown'}
                        <pre class="whitespace-pre-wrap rounded-lg bg-slate-50 p-4 text-xs leading-relaxed text-slate-700 dark:bg-slate-950 dark:text-slate-300">{mdText}</pre>
                      {:else if paneDoc.pane.kind === 'json'}
                        <pre class="max-h-[32rem] overflow-auto rounded-lg bg-slate-950 p-4 text-[11px] text-slate-300 tnum">{jsonText}</pre>
                      {/if}
                    </div>
                  </Card>
                {/if}
              {/if}
            {/if}
          {/if}
        </div>
      </div>
    {/if}
  {/if}
</div>

{#snippet PaneFormatCard()}
  <Card>
    <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
      <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Pane format — holon.plugin.toml</h3>
    </div>
    <div class="p-4">
      <pre class="overflow-auto rounded-lg bg-slate-950 p-3 text-[11px] leading-relaxed text-slate-300">{`[[panes]]
id = "summary"
title = "Weekly summary"
kind = "markdown"        # metrics | table | markdown | json
source_kind = "state"    # plugin | state
source_file = "summary.md"  # jailed: inside the plugin or var/state/<id>/`}</pre>
      <p class="mt-2 text-[11px] text-slate-400">
        Read-only by contract: no HTML, scripts or iframes — panes render escaped declarative data only.
      </p>
    </div>
  </Card>
{/snippet}
