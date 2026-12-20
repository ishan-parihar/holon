<script lang="ts">
  import type { Snippet } from 'svelte';

  let {
    open = $bindable(false),
    title = '',
    children
  }: { open?: boolean; title?: string; children?: Snippet } = $props();
</script>

{#if open}
  <div class="fixed inset-0 z-40" role="dialog" aria-modal="true">
    <button
      type="button"
      class="absolute inset-0 cursor-default bg-slate-950/40"
      aria-label="Close panel"
      onclick={() => (open = false)}
    ></button>
    <aside class="absolute inset-y-0 right-0 flex w-full max-w-lg flex-col border-l border-slate-200 bg-white shadow-2xl dark:border-slate-800 dark:bg-slate-900">
      <header class="flex items-center justify-between border-b border-slate-200 px-5 py-3 dark:border-slate-800">
        <h3 class="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h3>
        <button
          class="rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 dark:hover:bg-slate-800"
          aria-label="Close"
          onclick={() => (open = false)}>✕</button>
      </header>
      <div class="flex-1 overflow-y-auto p-5">
        {#if children}{@render children()}{/if}
      </div>
    </aside>
  </div>
{/if}
