# Holon web console (v2)

The Chair's loopback dashboard: a Svelte 5 SPA (`ui/` → `dist/`) served by a
stdlib `ThreadingHTTPServer` (`server.py`) with in-process `/api/v1/*`
projections and an SSE event bus. No Node at runtime — Node is build-time only
for the SPA (`npm run build` in `ui/`).

The retired OpenUI console (`holon_web.py`, `emitter.py`, `exec_panes.py`,
`assets/`) is preserved at git tag `pre-v2-legacy-web`.

## Layout

| file | role |
|---|---|
| `server.py` | HTTP handler, routing, SPA static + traversal guard |
| `http_auth.py` | lockscreen/JWT/CSRF gate (`AuthMixin` + `_State`) |
| `api/projections.py` | facade re-exporting the projection modules |
| `api/_shared.py` | TTL cache, read-only sqlite connect, shard DB discovery |
| `api/proj_topology.py` | `/api/v1/topology*` projections |
| `api/proj_runs.py` | `/api/v1/runs`, deck KPIs, shard stats |
| `api/evolution.py` | `/api/v1/evolution` projection |
| `api/actions.py` | `POST /api/v1/act` allowlisted action tokens |
| `api/schema.py` | OpenAPI-ish contract + `types.ts` generator |
| `api/events.py` | SSE bus (`/api/v1/events`), `MAX_CLIENTS` cap |
| `api/alerts.py` | needs-judgment alert computation |
| `service.toml` | supervised child of `holon.service` (`web-console`) |
| `ui/` | SvelteKit app; `npm run check` / `npm run build` → `dist/` |

## Run it

Production runs it as the `web-console` child of `holon.service`
(`argv = ["python3", "-m", "adapters.web.server", "--host", "127.0.0.1",
"--port", "8733"]`). For a manual smoke:

```sh
HOLON_HOME=~/holon python3 -m adapters.web.server --port 8733
```

Then open `http://127.0.0.1:8733`. Public access goes through `holon-gate`
(`127.0.0.1:8734`) behind cloudflared (`holon.ishanparihar.com`).

## Auth layers, outside-in

Gate JWT (dashboard-gate password) → optional Cloudflare Access JWT → Holon
lockscreen JWT (`[web] lockscreen_mode` in `holon.toml`: `always` / `tunnel` /
`off`; `tunnel` locks only non-loopback Hosts). Mutations additionally need the
per-session CSRF token from `GET /api/session` in `X-Holon-Session`.

## The claims

| claim | probe | false? |
|---|---|---|
| `session` | `/api/session` answers for the loopback and refuses a foreign Host | no |
| `panes` | every `/api/v1/*` GET returns the projection contract | no |
| `write` | `POST /api/v1/act` without CSRF is 403; mutating tokens need `confirm` | no |
| `stream` | `/api/v1/events` requires JWT cookie or `?st=` session token; 17th client → 429 | no |

The surface is proved by `tests/test_web_api_v1.py`, `tests/test_web_auth.py`,
`tests/test_web_sse_and_alerts.py`, and the Sprint-8 red-team soak
(`tests/test_v2_redteam_soak.py`) — all zero-mock, real socket, real handler.
