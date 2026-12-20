<script lang="ts">
  import type { Snippet } from 'svelte';

  export interface Column {
    key: string;
    label: string;
    align?: 'left' | 'right';
    render?: Snippet<[Record<string, unknown>]>;
    cls?: string;
  }

  let {
    columns, rows, empty = 'No rows.', onrow
  }: {
    columns: Column[];
    rows: Record<string, unknown>[];
    empty?: string;
    onrow?: (row: Record<string, unknown>) => void;
  } = $props();
</script>

<div class="overflow-x-auto">
  <table class="w-full text-sm">
    <thead>
      <tr class="border-b border-slate-200 text-left text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:border-slate-800 dark:text-slate-400">
        {#each columns as c}
          <th class="px-3 py-2 {c.align === 'right' ? 'text-right' : ''} {c.cls ?? ''}">{c.label}</th>
        {/each}
      </tr>
    </thead>
    <tbody>
      {#each rows as row, i}
        <tr
          class="border-b border-slate-100 last:border-0 hover:bg-slate-50 dark:border-slate-800/60 dark:hover:bg-slate-800/40 {onrow ? 'cursor-pointer' : ''}"
          onclick={() => onrow?.(row)}
          role={onrow ? 'button' : undefined}
        >
          {#each columns as c}
            <td class="px-3 py-2 {c.align === 'right' ? 'text-right tnum' : ''} {c.cls ?? ''}">
              {#if c.render}{@render c.render(row)}{:else}{String(row[c.key] ?? '—')}{/if}
            </td>
          {/each}
        </tr>
      {:else}
        <tr><td colspan={columns.length} class="px-3 py-8 text-center text-slate-400">{empty}</td></tr>
      {/each}
    </tbody>
  </table>
</div>
