<script lang="ts">
  import { page } from '$app/state';
  import ErrorBanner from '$lib/components/ErrorBanner.svelte';

  // Root error boundary: any render/load exception lands here instead of a
  // blank screen. `page.error` carries the SvelteKit Navigation/Http error.
  const detail = $derived.by(() => {
    const e = page.error as { message?: string } | null;
    return e?.message ? String(e.message) : 'The console hit an unexpected error.';
  });
</script>

<svelte:head><title>HOLON — error</title></svelte:head>

<div class="flex min-h-screen items-center justify-center bg-slate-950 p-6">
  <div class="w-full max-w-lg space-y-4">
    <div class="text-center">
      <div class="text-2xl">◈</div>
      <h1 class="mt-2 text-lg font-semibold text-slate-100">HOLON Command Deck</h1>
    </div>
    <ErrorBanner error={new Error(detail)} onretry={() => location.reload()} />
    <p class="tnum text-center text-xs text-slate-500">
      {page.url.pathname} · status {page.status}
    </p>
  </div>
</div>
