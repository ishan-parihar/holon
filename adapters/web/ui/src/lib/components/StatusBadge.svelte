<script lang="ts">
  let {
    severity = 'medium'
  }: { severity?: 'critical' | 'high' | 'medium' | 'low' | string } = $props();

  const cls: Record<string, string> = {
    critical: 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300',
    high: 'bg-rose-50 text-rose-600 dark:bg-rose-950/40 dark:text-rose-300',
    medium: 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300',
    low: 'bg-sky-100 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300',
    ok: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300',
    warn: 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300',
    bad: 'bg-rose-100 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300',
    info: 'bg-sky-100 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300',
    draft: 'bg-slate-200 text-slate-600 dark:bg-slate-800 dark:text-slate-300',
    active: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300',
    drifted: 'bg-amber-100 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300',
    approved: 'bg-sky-100 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300'
  };
</script>

<span class="inline-flex items-center rounded-md px-2 py-0.5 text-[11px] font-medium uppercase tracking-wide {cls[severity] ?? cls.info}">
  {severity}
</span>
