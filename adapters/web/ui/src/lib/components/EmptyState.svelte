<script lang="ts">
  import type { Snippet } from 'svelte';
  let {
    title = 'Nothing here', body = 'No data to show.', action
  }: { title?: string; body?: string; action?: Snippet } = $props();
</script>

<div class="flex flex-col items-center justify-center gap-2 rounded-xl border border-dashed border-slate-300 px-6 py-10 text-center dark:border-slate-700">
  <div class="text-sm font-medium text-slate-500 dark:text-slate-400">{title}</div>
  <div class="max-w-sm text-xs text-slate-400 dark:text-slate-500">{body}</div>
  {#if action}{@render action()}{/if}
</div>
