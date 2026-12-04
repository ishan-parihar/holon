# Decision-model lane: d3-nano is now the only local lane

## What changed

`holon.toml` `[classifier]` was already migrated to `d3-nano:latest` on 2026-11-17 (url
`http://127.0.0.1:11434/v1/systemone`, empty `key_file`, no fallback by design). The gap was
everywhere else.

Added `d3-nano` and `d3-mini` to `LOCAL_MODELS` in the decision-models client
(`~/.agents/skills/decision-models/scripts/decide.py`). Before this the client only knew `d1:2b`
and `d1:3b`, so `--model d3-nano` was refused with "not a decision model" even though the kernel
was already running it.

Verified on the live endpoint:

| question | result |
|---|---|
| `noul` — "Is this sentence about hiring?" | `d3-nano:latest` via `ollama-systemone`, p = 0.64 |
| `choice` — ashby / greenhouse / lever | winner `ashby`, p = 0.82 |

Both question types work on one endpoint. That is the property `span-01-lite` lacked (it rejects
`choice`), which is why the retired OpenRouter fallback was never a real second lane for triage.

## Still naming the old model

`d1:2b` / `d1:3b` survive in `departments/community-loo/` scripts. I did not change them: they are
a separate department's classifier with its own measured calibration, and swapping the model under
a tuned rubric silently changes its scores. That wants its own re-measurement, not a find-replace.

Every other hit was inside `backups/`, which should not be edited.

## Note on the lane's honesty

A local model that cannot be reached does not abstain quietly; it fails the call. That is better
than the cloud lanes, which returned "no opinion" for a whole winter while the heartbeat stayed
green. But it does mean the single-lane ladder has no second chance: if Ollama is down, decisions
stop rather than degrade. Worth a health check on the Ollama endpoint in the smoke suite.
