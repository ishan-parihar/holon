<script lang="ts">
  import { ApiError } from '../api/client';
  let { error, onretry }: { error: unknown; onretry?: () => void } = $props();

  const msg = $derived(error instanceof ApiError
    ? `${error.message}${error.fixHint ? ` — ${error.fixHint}` : ''}`
    : error instanceof Error ? error.message : String(error));
  const code = $derived(error instanceof ApiError ? error.code : 'error');
</script>

<div class="flex items-start gap-3 rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-200">
  <div class="min-w-0 flex-1">
    <div class="font-medium">{code}</div>
    <div class="mt-0.5 text-xs opacity-90">{msg}</div>
  </div>
  {#if onretry}
    <button class="shrink-0 rounded-md border border-rose-300 px-2 py-1 text-xs hover:bg-rose-100 dark:border-rose-800 dark:hover:bg-rose-900/40" onclick={onretry}>Retry</button>
  {/if}
</div>
