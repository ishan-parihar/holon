import type { Config } from '@sveltejs/kit';

// Pure SPA: nothing prerenders, every route resolves client-side against the
// stdlib API. `fallback: 'index.html'` in svelte.config.js serves deep links.
export const ssr = false;
export const prerender = false;
export const trailingSlash = 'never';
