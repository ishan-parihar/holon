# adapters/web/ui — Chair Console frontend

SvelteKit 2 + Svelte 5 (runes) + TypeScript strict + Tailwind CSS v4.
Build-time only: `npm run build` emits static files to `../dist`, served by
the stdlib Python server (`adapters/web/server.py`). **Zero Node in production.**

## Laws for agents editing this tree

- **Svelte 5 runes only** in `.svelte` files: `$state`, `$derived`, `$props`,
  `$effect`. No `let` + reassignment for reactive state, no `export let`,
  no stores-in-components when a rune works. Plain `.ts` modules (api/, lib)
  must NOT use runes — use Svelte stores (`svelte/store`) there.
- **API types come from `src/lib/api/types.ts` — AUTO-GENERATED** by
  `python3 -m adapters.web.api.schema`. Never hand-edit; change
  `adapters/web/api/schema.py` and regenerate.
- **All fetches go through `src/lib/api/client.ts`** (`api.*`). It handles
  401 → `holon:unauth` (LoginGate) and structured `{error:{code,message,
  fix_hint}}` via `ApiError`. Never raw `fetch` outside client.ts except
  `/api/auth/*` in LoginGate/Sidebar.
- **Mutations only via `api.act(token, params, sessionToken)`** →
  `POST /api/v1/act`. Always behind `ConfirmModal` (two-step) with
  `confirm: true`. Never send argv/paths — allowlisted tokens only.
- **Live updates via `src/lib/api/sse.ts` `bus`**: `bus.on(name, cb)` for
  typed events; `$alertsStore`/`$toastsStore`/`$connected` for UI. Pages
  bump a `tick` state to re-run their `$effect` loader on events — do not
  poll with setInterval.
- **Tailwind v4 tokens**: dark-first (`dark:` variants), `.tnum` class for
  all metrics/SHAs/timestamps (tabular-nums mono). Semantic pills via
  `StatusBadge` (`critical|high|medium|low|ok|warn|bad|info|draft|active|
  drifted|approved`).
- **`{@html}` is BANNED** on any server/untrusted data. Render text only.
- **Honest N/A**: never fake a number — `null` renders `N/A`, empty states
  use `EmptyState`, errors use `ErrorBanner`.

## Verify

```sh
npm run check   # svelte-check + tsc — must be 0 errors
npm run build   # emits ../dist (gitignored — rebuilt at cutover)
```
