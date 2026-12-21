<script lang="ts">
  let { onauthed }: { onauthed: () => void } = $props();

  let password = $state('');
  let busy = $state(false);
  let error = $state('');
  let configured = $state<boolean | null>(null);

  async function check() {
    try {
      const res = await fetch('/api/auth/status', { credentials: 'same-origin' });
      // 503 = lockscreen required but the instance has no password configured.
      if (res.status === 503) { configured = false; return; }
      const doc = await res.json();
      // The endpoint reports {authenticated, lockscreen} — there is no
      // `authed`/`configured` field (reading them left the form hidden behind
      // the "no password" banner on every lockscreen instance).
      configured = true;
      if (doc.authenticated) onauthed();
    } catch {
      configured = true;
    }
  }
  check();

  async function submit() {
    busy = true;
    error = '';
    try {
      const res = await fetch('/api/auth/login', {
        method: 'POST',
        credentials: 'same-origin',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ password })
      });
      if (!res.ok) {
        const doc = await res.json().catch(() => null);
        error = doc?.error?.message || `login failed (${res.status})`;
        return;
      }
      password = '';
      onauthed();
    } catch (e) {
      error = e instanceof Error ? e.message : 'login failed';
    } finally {
      busy = false;
    }
  }
</script>

<div class="flex h-screen items-center justify-center bg-slate-950 p-4">
  <form
    class="w-full max-w-sm rounded-2xl border border-slate-800 bg-slate-900 p-8 shadow-2xl"
    onsubmit={(e) => { e.preventDefault(); submit(); }}
  >
    <div class="mb-6 text-center">
      <div class="text-2xl">◈</div>
      <h1 class="mt-2 text-lg font-semibold text-slate-100">Holon Chair Console</h1>
      <p class="mt-1 text-xs text-slate-500">estate control plane — authenticated</p>
    </div>
    {#if configured === false}
      <p class="rounded-lg border border-amber-800 bg-amber-950/40 p-3 text-xs text-amber-300">
        No web password is configured on this instance. Set one via
        <code class="tnum">holon web passwd</code> or the installer.
      </p>
    {:else}
      <label class="block text-xs font-medium text-slate-400" for="pw">Password</label>
      <input
        id="pw"
        type="password"
        bind:value={password}
        autocomplete="current-password"
        class="mt-1 w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 outline-none focus:border-sky-600"
        placeholder="••••••••"
      />
      {#if error}
        <p class="mt-2 text-xs text-rose-400">{error}</p>
      {/if}
      <button
        type="submit"
        disabled={busy || !password}
        class="mt-4 w-full rounded-lg bg-sky-600 py-2 text-sm font-medium text-white hover:bg-sky-500 disabled:opacity-50"
      >
        {busy ? 'Checking…' : 'Unlock'}
      </button>
    {/if}
  </form>
</div>
