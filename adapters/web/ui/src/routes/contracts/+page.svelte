<script lang="ts">
  import { onMount } from 'svelte';
  import { api, ApiError, type SessionInfo } from '$lib/api/client';
  import { bus } from '$lib/api/sse';
  import type { ContractsDoc, ContractClause } from '$lib/api/types';
  import StatusBadge from '$lib/components/StatusBadge.svelte';
  import ProgressBar from '$lib/components/ProgressBar.svelte';
  import ConfirmModal from '$lib/components/ConfirmModal.svelte';
  import ErrorBanner from '$lib/components/ErrorBanner.svelte';
  import EmptyState from '$lib/components/EmptyState.svelte';
  import Card from '$lib/components/Card.svelte';

  let doc = $state<ContractsDoc | null>(null);
  let error = $state<unknown>(null);
  let session = $state<SessionInfo | null>(null);
  let revokeFor = $state<{ scope: string; clause: ContractClause } | null>(null);
  let revokeOpen = $state(false);
  let busy = $state(false);
  let actError = $state('');
  let tick = $state(0);

  async function load() {
    try { doc = await api.contracts(); error = null; }
    catch (e) { error = e; }
  }
  $effect(() => { tick; load(); });
  onMount(async () => {
    bus.on('*', () => tick++);
    try { session = await api.session(); } catch { /* optional */ }
  });

  async function revoke() {
    if (!revokeFor || !session) return;
    busy = true; actError = '';
    try {
      await api.act('contract.revoke', {
        scope: revokeFor.scope,
        clause_id: revokeFor.clause.id,
        confirm: true
      }, session.token);
      revokeOpen = false; revokeFor = null; tick++;
    } catch (e) {
      actError = e instanceof ApiError
        ? `${e.message}${e.fixHint ? ` — ${e.fixHint}` : ''}` : String(e);
    } finally { busy = false; }
  }

  const allClauses = $derived(
    (doc?.repos ?? []).flatMap((r) =>
      r.clauses.map((c) => ({ ...c, scope: r.scope, repo_error: r.error })))
  );
</script>

<div class="space-y-4">
  <header>
    <h1 class="text-xl font-semibold text-slate-900 dark:text-slate-100">Permits &amp; External Actions</h1>
    <p class="tnum text-xs text-slate-400">{allClauses.length} EA-* clauses across the estate</p>
  </header>

  {#if error}<ErrorBanner {error} onretry={load} />{/if}

  {#if doc}
    {#if allClauses.length === 0}
      <EmptyState title="No clauses" body="No external_actions.contract.toml clauses found in any repo." />
    {/if}
    <div class="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      {#each allClauses as c (c.scope + c.id)}
        <Card>
          <div class="flex items-start justify-between gap-2 p-3">
            <div>
              <div class="tnum text-[10px] text-slate-400">{c.scope}</div>
              <div class="tnum text-sm font-semibold text-slate-900 dark:text-slate-100">{c.id}</div>
            </div>
            <StatusBadge severity={c.drifted ? 'drifted' : c.status} />
          </div>
          <div class="space-y-2 px-3 pb-3 text-xs">
            {#if c.summary}<div class="text-slate-600 dark:text-slate-300">{c.summary}</div>{/if}
            <div class="tnum flex justify-between text-slate-400">
              <span>channel</span><span>{c.channel ?? '—'}</span>
            </div>
            <div class="tnum flex justify-between text-slate-400">
              <span>entry</span><span class="truncate">{c.entrypoint ?? '—'}</span>
            </div>
            <div class="tnum flex justify-between text-slate-400">
              <span>pinned</span><span>{(c.pinned_sha256 ?? '—').slice(0, 12)}</span>
            </div>
            <div class="tnum flex justify-between text-slate-400">
              <span>live</span>
              <span class={c.drifted ? 'text-amber-600 dark:text-amber-400' : ''}>
                {(c.live_sha256 ?? '—').slice(0, 12)}{c.drifted ? ' ⚠ drift' : ''}
              </span>
            </div>
            {#if c.max_per_day != null}
              <div>
                <div class="tnum mb-0.5 flex justify-between text-slate-400">
                  <span>daily use</span><span>{c.used_today ?? 0}/{c.max_per_day}</span>
                </div>
                <ProgressBar pct={c.max_per_day ? ((c.used_today ?? 0) / c.max_per_day) * 100 : null} />
              </div>
            {/if}
            {#if c.max_spend_usd != null}
              <div class="tnum flex justify-between text-slate-400">
                <span>spend cap</span>
                <span class={c.max_spend_usd === 0 ? 'font-medium text-emerald-600 dark:text-emerald-400' : ''}>
                  ${c.max_spend_usd.toFixed(2)}{c.max_spend_usd === 0 ? ' (locked $0)' : ''}
                </span>
              </div>
            {/if}
            {#if c.status === 'active'}
              <button
                class="mt-1 w-full rounded-md border border-rose-200 px-2 py-1 text-xs text-rose-600 hover:bg-rose-50 dark:border-rose-900 dark:hover:bg-rose-950/30"
                onclick={() => { revokeFor = { scope: c.scope, clause: c }; revokeOpen = true; }}
              >Revoke…</button>
            {/if}
          </div>
        </Card>
      {/each}
    </div>
  {/if}

  <ConfirmModal
    bind:open={revokeOpen}
    title="Revoke clause?"
    confirmLabel="Revoke"
    busy={busy}
    error={actError}
    onconfirm={revoke}
  >
    {#if revokeFor}
      <span class="tnum">{revokeFor.clause.id}</span> in {revokeFor.scope} will be revoked via the audited act path.
    {/if}
  </ConfirmModal>
</div>
