<script lang="ts">
  import { page } from '$app/state';
  import { onMount } from 'svelte';
  import { api, ApiError, type SessionInfo } from '$lib/api/client';
  import { bus } from '$lib/api/sse';
  import type { TopologyScope, LintFinding } from '$lib/api/types';
  import StatusBadge from '$lib/components/StatusBadge.svelte';
  import ProgressBar from '$lib/components/ProgressBar.svelte';
  import ConfirmModal from '$lib/components/ConfirmModal.svelte';
  import ErrorBanner from '$lib/components/ErrorBanner.svelte';
  import EmptyState from '$lib/components/EmptyState.svelte';
  import Card from '$lib/components/Card.svelte';

  const scope = $derived(decodeURIComponent(page.params.scope ?? ''));

  let doc = $state<TopologyScope | null>(null);
  let error = $state<unknown>(null);
  let session = $state<SessionInfo | null>(null);
  let busy = $state(false);
  let actMsg = $state('');
  let actError = $state('');
  let intakeOpen = $state(false);
  let refreshOpen = $state(false);
  let tick = $state(0);

  async function load() {
    try { doc = await api.topologyScope(scope); error = null; }
    catch (e) { error = e; }
  }
  $effect(() => { scope; tick; load(); });
  onMount(async () => {
    bus.on('*', () => tick++);
    try { session = await api.session(); } catch { /* optional */ }
  });

  async function runAction(action: string) {
    if (!session) { actError = 'no session token'; return; }
    busy = true; actError = ''; actMsg = '';
    try {
      const r = await api.act(action, { scope, confirm: true }, session.token);
      actMsg = `${action} ok (${r.duration_s}s)`;
      tick++;
    } catch (e) {
      actError = e instanceof ApiError
        ? `${e.message}${e.fixHint ? ` — ${e.fixHint}` : ''}` : String(e);
    } finally { busy = false; }
  }

  const brief = $derived(doc?.brief && !('error' in (doc.brief as object))
    ? doc.brief as Record<string, unknown> : null);
  const lint = $derived(doc?.lint && !('error' in (doc.lint as object))
    ? doc.lint as { counts: Record<string, number>; findings: LintFinding[] } : null);
</script>

<div class="space-y-4">
  <header class="flex flex-wrap items-center justify-between gap-3">
    <div>
      <h1 class="tnum text-xl font-semibold text-slate-900 dark:text-slate-100">{scope}</h1>
      <p class="text-xs text-slate-400">dept drill-down — brief, processes, lint, roster</p>
    </div>
    <div class="flex gap-2">
      <button class="rounded-md border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
        onclick={() => (intakeOpen = true)}>Run intake…</button>
      <button class="rounded-md border border-slate-300 px-3 py-1 text-xs hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
        onclick={() => (refreshOpen = true)}>Refresh report…</button>
    </div>
  </header>

  {#if actMsg}<div class="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/30 dark:text-emerald-300">{actMsg}</div>{/if}
  {#if actError}<ErrorBanner error={actError} />{/if}
  {#if error}<ErrorBanner {error} onretry={load} />{/if}

  {#if doc}
    <div class="grid gap-4 xl:grid-cols-2">
      <Card>
        <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
          <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">HOD brief</h3>
        </div>
        {#if brief?.markdown}
          <pre class="max-h-[480px] overflow-auto whitespace-pre-wrap p-4 text-xs leading-relaxed text-slate-600 dark:text-slate-300">{String(brief.markdown)}</pre>
        {:else}
          <div class="p-4"><EmptyState title="No brief" body="brief payload unavailable for this scope." /></div>
        {/if}
      </Card>

      <div class="space-y-4">
        <Card>
          <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Processes</h3>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800">
            {#each doc.processes ?? [] as p (p.process_id)}
              <div class="px-4 py-2.5">
                <div class="flex items-center justify-between">
                  <span class="tnum text-sm font-medium text-slate-800 dark:text-slate-200">{p.process_id}</span>
                  <StatusBadge severity={p.mode_observed === 'agentic' ? 'warn' : 'ok'} />
                </div>
                <div class="tnum mt-1 flex flex-wrap gap-x-4 gap-y-0.5 text-[11px] text-slate-400">
                  <span>{p.mode_declared ?? '—'} → {p.mode_observed ?? '—'}</span>
                  <span>runs {p.run_count ?? 0}</span>
                  <span>ok {p.success_rate == null ? 'N/A' : `${(p.success_rate * 100).toFixed(0)}%`}</span>
                  {#if p.avg_duration_s != null}<span>{p.avg_duration_s.toFixed(1)}s avg</span>{/if}
                </div>
                {#if p.notes?.length}
                  <div class="mt-1 text-[11px] text-slate-400">{p.notes.join(' · ')}</div>
                {/if}
              </div>
            {:else}
              <div class="p-4"><EmptyState title="No processes" body="No PR-* records bound to this scope." /></div>
            {/each}
          </div>
        </Card>

        <Card>
          <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
              dept lint {lint ? `· E${lint.counts?.error ?? 0} W${lint.counts?.warning ?? 0}` : ''}
            </h3>
          </div>
          <div class="max-h-80 divide-y divide-slate-100 overflow-y-auto dark:divide-slate-800">
            {#each lint?.findings ?? [] as f, i (i)}
              <details class="px-4 py-2 text-xs">
                <summary class="cursor-pointer">
                  <StatusBadge severity={f.severity === 'error' ? 'bad' : 'warn'} />
                  <span class="tnum ml-2 font-medium text-slate-700 dark:text-slate-200">{f.rule_id}</span>
                  <span class="ml-2 text-slate-500">{f.message}</span>
                </summary>
                <div class="mt-2 space-y-1 pl-2 text-[11px] text-slate-500">
                  {#if f.why}<div><span class="font-medium">why:</span> {f.why}</div>{/if}
                  {#if f.fix_hint}<div><span class="font-medium">fix:</span> {f.fix_hint}</div>{/if}
                  {#if f.context_refs?.length}<div class="tnum">refs: {f.context_refs.join(', ')}</div>{/if}
                </div>
              </details>
            {:else}
              <div class="p-4 text-xs text-slate-400">{lint ? 'No findings.' : 'Lint unavailable.'}</div>
            {/each}
          </div>
        </Card>

        <Card>
          <div class="border-b border-slate-200 px-4 py-2.5 dark:border-slate-800">
            <h3 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">Roster</h3>
          </div>
          <div class="divide-y divide-slate-100 dark:divide-slate-800">
            {#each doc.roster ?? [] as e (e.id)}
              <div class="flex items-center justify-between px-4 py-2 text-xs">
                <div>
                  <span class="font-medium text-slate-800 dark:text-slate-200">{e.name}</span>
                  <span class="ml-2 text-slate-400">{e.title}</span>
                </div>
                <div class="tnum flex items-center gap-2 text-slate-400">
                  <span>{e.dept ?? '—'}</span>
                  <StatusBadge severity={e.status === 'active' ? 'active' : 'draft'} />
                </div>
              </div>
            {:else}
              <div class="p-4 text-xs text-slate-400">No employees in this scope's shard.</div>
            {/each}
          </div>
        </Card>
      </div>
    </div>
  {/if}

  <ConfirmModal bind:open={intakeOpen} title="Run deterministic intake?"
    confirmLabel="Run intake" busy={busy} error={actError} onconfirm={() => runAction('evolution.run_intake')}>
    Deterministic $0 intake for <span class="tnum">{scope}</span> — scans for missing processes, no agent spend.
  </ConfirmModal>
  <ConfirmModal bind:open={refreshOpen} title="Refresh dept report?"
    confirmLabel="Refresh" busy={busy} error={actError} onconfirm={() => runAction('report.refresh')}>
    Regenerate the dept report for <span class="tnum">{scope}</span>.
  </ConfirmModal>
</div>
