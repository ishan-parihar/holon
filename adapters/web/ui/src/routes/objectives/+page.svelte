<script lang="ts">
  import { onMount } from 'svelte';
  import { api, ApiError, type SessionInfo } from '$lib/api/client';
  import { bus } from '$lib/api/sse';
  import type { ObjectivesDoc, ObjectiveNode } from '$lib/api/types';
  import StatusBadge from '$lib/components/StatusBadge.svelte';
  import ConfirmModal from '$lib/components/ConfirmModal.svelte';
  import Drawer from '$lib/components/Drawer.svelte';
  import ErrorBanner from '$lib/components/ErrorBanner.svelte';
  import EmptyState from '$lib/components/EmptyState.svelte';
  import Card from '$lib/components/Card.svelte';

  let doc = $state<ObjectivesDoc | null>(null);
  let error = $state<unknown>(null);
  let session = $state<SessionInfo | null>(null);
  let filter = $state('');
  let stateFilter = $state('');
  let selected = $state<ObjectiveNode | null>(null);
  let drawerOpen = $state(false);
  let promoteFor = $state<ObjectiveNode | null>(null);
  let promoteOpen = $state(false);
  let busy = $state(false);
  let actError = $state('');
  let tick = $state(0);

  async function load() {
    try {
      doc = await api.objectives();
      error = null;
    } catch (e) { error = e; }
  }

  $effect(() => { tick; load(); });
  onMount(async () => {
    bus.on('*', () => tick++);
    try { session = await api.session(); } catch { /* CSRF token optional until first act */ }
  });

  function flat(nodes: ObjectiveNode[], out: ObjectiveNode[] = []): ObjectiveNode[] {
    for (const n of nodes) { out.push(n); flat(n.children, out); }
    return out;
  }

  const all = $derived(doc ? flat(doc.objectives) : []);
  const filtered = $derived(all.filter((n) => {
    if (stateFilter && n.state !== stateFilter) return false;
    if (filter) {
      const q = filter.toLowerCase();
      return (n.title + ' ' + n.qid + ' ' + n.id).toLowerCase().includes(q);
    }
    return true;
  }));

  const states = $derived([...new Set(all.map((n) => n.state))].sort());

  async function promote() {
    if (!promoteFor || !session) return;
    busy = true;
    actError = '';
    try {
      await api.act('board.promote_objective', {
        objective_id: promoteFor.qid,
        to: 'approved',
        confirm: true
      }, session.token);
      promoteOpen = false;
      promoteFor = null;
      tick++;
    } catch (e) {
      actError = e instanceof ApiError
        ? `${e.message}${e.fixHint ? ` — ${e.fixHint}` : ''}`
        : String(e);
    } finally {
      busy = false;
    }
  }

  function openNode(n: ObjectiveNode) {
    selected = n;
    drawerOpen = true;
  }

  const f = (n: ObjectiveNode, k: string) => n.fields?.[k];
  const arr = (n: ObjectiveNode, k: string): unknown[] => {
    const v = f(n, k);
    return Array.isArray(v) ? v : [];
  };
</script>

<div class="space-y-4">
  <header class="flex flex-wrap items-center justify-between gap-3">
    <div>
      <h1 class="text-xl font-semibold text-slate-900 dark:text-slate-100">Board &amp; Objectives</h1>
      <p class="tnum text-xs text-slate-400">
        {all.length} nodes · score {doc?.overall_score ? JSON.stringify(doc.overall_score) : 'N/A'}
      </p>
    </div>
    <div class="flex gap-2">
      <input bind:value={filter} placeholder="filter…"
        class="w-44 rounded-md border border-slate-300 bg-white px-2 py-1 text-sm dark:border-slate-700 dark:bg-slate-900" />
      <select bind:value={stateFilter}
        class="rounded-md border border-slate-300 bg-white px-2 py-1 text-sm dark:border-slate-700 dark:bg-slate-900">
        <option value="">all states</option>
        {#each states as s}<option value={s}>{s}</option>{/each}
      </select>
    </div>
  </header>

  {#if error}<ErrorBanner {error} onretry={load} />{/if}

  {#if doc}
    <div class="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
      {#each filtered as n (n.qid)}
        <button class="text-left" onclick={() => openNode(n)}>
          <Card>
            <div class="flex items-start justify-between gap-2 p-3">
              <div class="min-w-0">
                <div class="tnum text-[10px] text-slate-400">{n.qid} · {n.ns}</div>
                <div class="mt-0.5 truncate text-sm font-medium text-slate-800 dark:text-slate-200">{n.title}</div>
              </div>
              <StatusBadge severity={n.state} />
            </div>
            <div class="flex flex-wrap gap-1 px-3 pb-3">
              {#each n.gap_codes.slice(0, 4) as g}
                <span class="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:bg-amber-950/50 dark:text-amber-300">{g}</span>
              {/each}
              {#if n.gap_codes.length > 4}
                <span class="text-[10px] text-slate-400">+{n.gap_codes.length - 4}</span>
              {/if}
            </div>
          </Card>
        </button>
      {:else}
        <div class="md:col-span-2 xl:col-span-3">
          <EmptyState title="No objectives match" body="Adjust the filter or state." />
        </div>
      {/each}
    </div>
  {/if}

  <Drawer bind:open={drawerOpen} title={selected ? `${selected.qid} — ${selected.title}` : ''}>
    {#if selected}
      <div class="space-y-5 text-sm">
        <div class="flex items-center gap-2">
          <StatusBadge severity={selected.state} />
          <span class="tnum text-xs text-slate-400">{selected.ns} · {selected.kind}</span>
        </div>

        <section>
          <h4 class="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">SMART</h4>
          <dl class="grid grid-cols-2 gap-x-4 gap-y-1 tnum text-xs">
            {#each ['metric', 'baseline', 'target', 'unit', 'deadline'] as k}
              {#if f(selected, k) != null}
                <dt class="text-slate-400">{k}</dt><dd class="text-slate-700 dark:text-slate-300">{String(f(selected, k))}</dd>
              {/if}
            {/each}
          </dl>
        </section>

        {#if arr(selected, 'assumptions').length}
          <section>
            <h4 class="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">Assumptions</h4>
            <ul class="list-inside list-disc space-y-0.5 text-xs text-slate-600 dark:text-slate-300">
              {#each arr(selected, 'assumptions') as a}<li>{String(a)}</li>{/each}
            </ul>
          </section>
        {/if}

        {#if arr(selected, 'failure_modes').length}
          <section>
            <h4 class="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">Failure modes</h4>
            <ul class="list-inside list-disc space-y-0.5 text-xs text-slate-600 dark:text-slate-300">
              {#each arr(selected, 'failure_modes') as a}<li>{String(a)}</li>{/each}
            </ul>
          </section>
        {/if}

        {#if arr(selected, 'anti_goals').length}
          <section>
            <h4 class="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">Anti-goals</h4>
            <ul class="list-inside list-disc space-y-0.5 text-xs text-slate-600 dark:text-slate-300">
              {#each arr(selected, 'anti_goals') as a}<li>{String(a)}</li>{/each}
            </ul>
          </section>
        {/if}

        {#if arr(selected, 'kill_criteria').length}
          <section>
            <h4 class="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">Kill criteria</h4>
            <ul class="list-inside list-disc space-y-0.5 text-xs text-slate-600 dark:text-slate-300">
              {#each arr(selected, 'kill_criteria') as a}<li>{String(a)}</li>{/each}
            </ul>
          </section>
        {/if}

        {#if selected.gaps.length}
          <section>
            <h4 class="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">Gaps ({selected.gaps.length})</h4>
            <ul class="space-y-1">
              {#each selected.gaps as g}
                <li class="rounded-md bg-amber-50 px-2 py-1 text-xs text-amber-800 dark:bg-amber-950/30 dark:text-amber-300">
                  <span class="tnum font-medium">{g.code}</span> — {g.message}
                  {#if g.remediation}<div class="mt-0.5 text-[11px] opacity-80">fix: {g.remediation}</div>{/if}
                </li>
              {/each}
            </ul>
          </section>
        {/if}

        {#if selected.attachments.length}
          <section>
            <h4 class="mb-1 text-xs font-semibold uppercase tracking-wider text-slate-500">Bound</h4>
            <ul class="space-y-0.5 tnum text-xs text-slate-600 dark:text-slate-300">
              {#each selected.attachments as a}<li>{a.qid} — {a.title}</li>{/each}
            </ul>
          </section>
        {/if}

        {#if ['draft', 'proposed'].includes(selected.state)}
          <button
            class="w-full rounded-lg border border-emerald-300 bg-emerald-50 px-3 py-2 text-sm font-medium text-emerald-800 hover:bg-emerald-100 dark:border-emerald-800 dark:bg-emerald-950/30 dark:text-emerald-300"
            onclick={() => { promoteFor = selected; promoteOpen = true; }}
          >Promote objective…</button>
        {/if}
      </div>
    {/if}
  </Drawer>

  <ConfirmModal
    bind:open={promoteOpen}
    title="Promote objective?"
    confirmLabel="Promote to approved"
    busy={busy}
    error={actError}
    onconfirm={promote}
  >
    {#if promoteFor}
      <span class="tnum">{promoteFor.qid}</span> — {promoteFor.title}
      will move draft → approved after the SMART/first-principles/inversion gate passes server-side.
    {/if}
  </ConfirmModal>
</div>
