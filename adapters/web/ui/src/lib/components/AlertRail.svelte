<script lang="ts">
  import { alertsStore } from '../api/sse';
  import type { AlertItem } from '../api/types';
  import StatusBadge from './StatusBadge.svelte';

  function sev(item: AlertItem) {
    return item.severity;
  }
</script>

<aside class="flex h-full flex-col">
  <header class="border-b border-slate-200 px-4 py-3 dark:border-slate-800">
    <h2 class="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
      Alert rail
    </h2>
  </header>
  <div class="flex-1 space-y-2 overflow-y-auto p-3">
    {#each $alertsStore as a (a.id)}
      <button
        class="w-full rounded-lg border border-slate-200 bg-white p-3 text-left hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900 dark:hover:border-slate-700"
        title={a.detail || a.title}
      >
        <div class="flex items-center justify-between gap-2">
          <StatusBadge severity={sev(a)} />
          <span class="tnum text-[10px] text-slate-400">{a.ts?.slice(5, 16).replace('T', ' ')}</span>
        </div>
        <div class="mt-1.5 line-clamp-2 text-xs font-medium text-slate-800 dark:text-slate-200">{a.title}</div>
        <div class="mt-1 flex items-center gap-2 text-[10px] text-slate-400">
          <span class="tnum">{a.scope}</span>
          {#if a.category}<span>· {a.category}</span>{/if}
        </div>
      </button>
    {:else}
      <div class="px-2 py-8 text-center text-xs text-slate-400">No active alerts.</div>
    {/each}
  </div>
</aside>
