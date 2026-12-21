<script lang="ts">
  import { page } from '$app/state';
  import { connected } from '../api/sse';

  const items = [
    { href: '/', label: 'Command Deck', icon: '◈' },
    { href: '/objectives', label: 'Objectives', icon: '◎' },
    { href: '/contracts', label: 'Permits', icon: '§' },
    { href: '/topology', label: 'Topology', icon: '⌘' },
    { href: '/evolution', label: 'Evolution', icon: '↻' },
    { href: '/runs', label: 'Runs', icon: '▶' },
    { href: '/plugins', label: 'Plugins', icon: '⬡' }
  ];

  let { open = false }: { open?: boolean } = $props();
  let theme = $state('dark');

  $effect(() => {
    theme = localStorage.getItem('holon-theme')
      ?? (matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');
    document.documentElement.classList.toggle('dark', theme === 'dark');
  });

  function toggleTheme() {
    theme = theme === 'dark' ? 'light' : 'dark';
    localStorage.setItem('holon-theme', theme);
    document.documentElement.classList.toggle('dark', theme === 'dark');
  }

  async function logout() {
    await fetch('/api/auth/logout', { method: 'POST', credentials: 'same-origin' })
      .catch(() => {});
    location.reload();
  }
</script>

<nav class="flex h-full flex-col">
  <div class="flex items-center gap-2 px-4 py-4">
    <span class="text-lg">◈</span>
    <span class="text-sm font-semibold tracking-wide text-slate-900 dark:text-slate-100">HOLON</span>
    <span class="ml-auto flex items-center gap-1.5" title={$connected ? 'live' : 'reconnecting'}>
      <span class="inline-block h-2 w-2 rounded-full {$connected ? 'bg-emerald-500' : 'bg-amber-500 animate-pulse'}"></span>
    </span>
  </div>
  <ul class="flex-1 space-y-0.5 px-2">
    {#each items as item}
      <li>
        <a
          href={item.href}
          class="flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors
            {page.url.pathname === item.href
              || (item.href !== '/' && page.url.pathname.startsWith(item.href))
              ? 'bg-slate-200 font-medium text-slate-900 dark:bg-slate-800 dark:text-slate-100'
              : 'text-slate-600 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800/60'}"
        >
          <span class="w-4 text-center text-xs opacity-70">{item.icon}</span>
          {item.label}
        </a>
      </li>
    {/each}
  </ul>
  <div class="border-t border-slate-200 p-3 dark:border-slate-800">
    <div class="flex items-center gap-1">
      <button
        class="rounded-md px-2 py-1 text-xs text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
        onclick={toggleTheme}
        title="Toggle theme">{theme === 'dark' ? '☀' : '☾'}</button>
      <button
        class="ml-auto rounded-md px-2 py-1 text-xs text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
        onclick={logout}
        title="Lock / sign out">⏻</button>
    </div>
  </div>
</nav>
