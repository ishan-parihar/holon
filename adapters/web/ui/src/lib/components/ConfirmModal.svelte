<script lang="ts">
  import type { Snippet } from 'svelte';

  /**
   * Two-step mutation confirm. Step 1 shows what will happen; step 2 requires
   * an explicit second click (and, for `danger`, typing nothing — the server
   * still enforces confirm=true + ChairProof, this is UX defense-in-depth).
   */
  let {
    open = $bindable(false),
    title,
    body,
    confirmLabel = 'Confirm',
    busy = false,
    error = '',
    onconfirm,
    children
  }: {
    open?: boolean;
    title: string;
    body?: Snippet | string;
    confirmLabel?: string;
    busy?: boolean;
    error?: string;
    onconfirm: () => void;
    children?: Snippet;
  } = $props();

  let armed = $state(false);

  $effect(() => {
    if (!open) armed = false;
  });

  function key(e: KeyboardEvent) {
    if (e.key === 'Escape') open = false;
  }
</script>

<svelte:window onkeydown={key} />

{#if open}
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/50 p-4" role="dialog" aria-modal="true">
    <div class="w-full max-w-md rounded-xl border border-slate-200 bg-white p-5 shadow-xl dark:border-slate-700 dark:bg-slate-900">
      <h3 class="text-sm font-semibold text-slate-900 dark:text-slate-100">{title}</h3>
      <div class="mt-2 text-sm text-slate-600 dark:text-slate-300">
        {#if typeof body === 'string'}{body}{:else if body}{@render body()}{/if}
        {#if children}{@render children()}{/if}
      </div>
      {#if error}
        <div class="mt-3 rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:border-rose-900 dark:bg-rose-950/40 dark:text-rose-300">
          {error}
        </div>
      {/if}
      <div class="mt-5 flex justify-end gap-2">
        <button
          class="rounded-md px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800"
          onclick={() => (open = false)}>Cancel</button>
        {#if armed}
          <button
            class="rounded-md bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-500 disabled:opacity-50"
            disabled={busy}
            onclick={() => { onconfirm(); }}>
            {busy ? 'Working…' : `Yes — ${confirmLabel}`}
          </button>
        {:else}
          <button
            class="rounded-md border border-amber-300 bg-amber-50 px-3 py-1.5 text-sm font-medium text-amber-800 hover:bg-amber-100 dark:border-amber-800 dark:bg-amber-950/40 dark:text-amber-300"
            onclick={() => (armed = true)}>
            {confirmLabel}…
          </button>
        {/if}
      </div>
    </div>
  </div>
{/if}
