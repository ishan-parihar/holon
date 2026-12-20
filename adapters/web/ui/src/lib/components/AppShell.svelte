<script lang="ts">
  import { onMount, onDestroy, type Snippet } from 'svelte';
  import { page } from '$app/state';
  import { api, ApiError } from '../api/client';
  import { bus, toastsStore } from '../api/sse';
  import Sidebar from './Sidebar.svelte';
  import LoginGate from './LoginGate.svelte';
  import StatusBadge from './StatusBadge.svelte';

  let { children }: { children: Snippet } = $props();

  let authed = $state<boolean | null>(null);
  let mobileNav = $state(false);

  const onUnauth = () => { authed = false; bus.stop(); };

  onMount(() => {
    window.addEventListener('holon:unauth', onUnauth);
    (async () => {
      try {
        await api.health();
        // Probe an authed endpoint; 401 → LoginGate.
        await api.deck();
        authed = true;
        bus.connect();
      } catch (e) {
        authed = e instanceof ApiError && e.status === 401 ? false : true;
        if (authed) bus.connect();
      }
    })();
  });

  onDestroy(() => {
    window.removeEventListener('holon:unauth', onUnauth);
    bus.stop();
  });
</script>

{#if authed === null}
  <div class="flex h-screen items-center justify-center text-sm text-slate-400">Loading…</div>
{:else if authed === false}
  <LoginGate onauthed={() => { authed = true; bus.connect(); }} />
{:else}
  <div class="flex h-screen overflow-hidden">
    <!-- Desktop sidebar -->
    <aside class="hidden w-56 shrink-0 border-r border-slate-200 bg-white md:block dark:border-slate-800 dark:bg-slate-900">
      <Sidebar />
    </aside>
    <!-- Mobile top bar -->
    <div class="flex flex-1 flex-col overflow-hidden">
      <header class="flex items-center gap-3 border-b border-slate-200 bg-white px-4 py-2 md:hidden dark:border-slate-800 dark:bg-slate-900">
        <button class="rounded-md p-1 hover:bg-slate-100 dark:hover:bg-slate-800" onclick={() => (mobileNav = !mobileNav)} aria-label="Menu">☰</button>
        <span class="text-sm font-semibold">HOLON</span>
      </header>
      {#if mobileNav}
        <div class="absolute inset-x-0 top-12 z-30 h-64 border-b border-slate-200 bg-white md:hidden dark:border-slate-800 dark:bg-slate-900">
          <Sidebar />
        </div>
      {/if}
      <main class="flex-1 overflow-y-auto p-4 md:p-6">
        {@render children()}
      </main>
    </div>
  </div>

  <!-- Toast stack -->
  <div class="pointer-events-none fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2">
    {#each $toastsStore as t (t.id)}
      <div class="pointer-events-auto flex items-start gap-2 rounded-lg border border-slate-200 bg-white p-3 shadow-lg dark:border-slate-700 dark:bg-slate-900">
        <StatusBadge severity={t.item.severity} />
        <div class="min-w-0 flex-1">
          <div class="truncate text-xs font-medium text-slate-800 dark:text-slate-200">{t.item.title}</div>
          <div class="tnum text-[10px] text-slate-400">{t.item.scope}</div>
        </div>
        <button class="text-slate-300 hover:text-slate-500" onclick={() => bus.dismissToast(t.id)}>✕</button>
      </div>
    {/each}
  </div>
{/if}
