import adapter from '@sveltejs/adapter-static';
import { vitePreprocess } from '@sveltejs/vite-plugin-svelte';

/** @type {import('@sveltejs/kit').Config} */
const config = {
  preprocess: vitePreprocess(),
  kit: {
    // SPA mode: prerender nothing, emit index.html fallback so dynamic
    // routes like /topology/[scope] resolve client-side. Output lands in
    // adapters/web/dist — served by the stdlib Python server.
    adapter: adapter({ fallback: 'index.html', pages: '../dist', assets: '../dist' }),
    paths: { relative: false }
  }
};

export default config;
