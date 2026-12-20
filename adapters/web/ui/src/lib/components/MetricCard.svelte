<script lang="ts">
  let {
    label, value, hint, tone = 'default'
  }: { label: string; value: string | number; hint?: string; tone?: 'default' | 'good' | 'warn' | 'bad' } = $props();

  const toneCls = {
    default: 'text-slate-900 dark:text-slate-100',
    good: 'text-emerald-600 dark:text-emerald-400',
    warn: 'text-amber-600 dark:text-amber-400',
    bad: 'text-rose-600 dark:text-rose-400'
  };
</script>

<div class="rounded-xl border border-slate-200 bg-white px-4 py-3 shadow-sm dark:border-slate-800 dark:bg-slate-900">
  <div class="text-[11px] font-medium uppercase tracking-wider text-slate-500 dark:text-slate-400">{label}</div>
  <div class="tnum mt-1 text-2xl font-semibold {toneCls[tone]}">{value}</div>
  {#if hint}<div class="mt-0.5 text-xs text-slate-400 dark:text-slate-500">{hint}</div>{/if}
</div>
