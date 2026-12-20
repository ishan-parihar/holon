<script lang="ts">
  let { pct, tone = 'auto' }: { pct: number | null | undefined; tone?: 'auto' | 'emerald' | 'amber' | 'rose' | 'sky' } = $props();

  const v = $derived(pct == null ? null : Math.max(0, Math.min(100, pct)));
  const auto = $derived(
    tone !== 'auto' ? tone
    : v == null ? 'sky'
    : v >= 80 ? 'emerald' : v >= 50 ? 'amber' : 'rose'
  );
  const bar = $derived({
    emerald: 'bg-emerald-500', amber: 'bg-amber-500',
    rose: 'bg-rose-500', sky: 'bg-sky-500'
  }[auto]);
</script>

<div class="h-1.5 w-full overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800" title={v == null ? 'N/A' : `${v.toFixed(0)}%`}>
  {#if v != null}
    <div class="h-full rounded-full {bar} transition-all" style="width: {v}%"></div>
  {:else}
    <div class="h-full w-full bg-slate-300/50 dark:bg-slate-700/50"></div>
  {/if}
</div>
