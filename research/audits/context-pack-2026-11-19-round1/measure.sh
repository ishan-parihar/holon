#!/usr/bin/env bash
# Re-derive E7 (kernel smokes), E8 (holon.toml dept checks) and E9 (guard tests).
# Kept beside the spec so a reviewer with no session history can re-run the numbers
# instead of trusting them.
set -uo pipefail
export XDG_RUNTIME_DIR=/run/user/$(id -u)
H=${HOLON_HOME:-/home/ishanp/holon}
PY=${HOLON_PYTHON:-$HOME/organism/mcp-venv/bin/python}
AG=${HOLON_AGENT_USER:-holon-agent-01m4sf0wr27mgs9e1327aqxp1z}

echo "== E7: kernel smokes =="
timeout 700 holon --home "$H" smoke --dept career-pipeline 2>&1 \
  | awk '/^ok/{o++} /^warn/{w++} /^FAIL/{f++} END{printf "ok=%d warn=%d fail=%d\n",o,w,f}'

echo "== E9: guard tests =="
(cd "$H" && timeout 300 "$PY" -m pytest -q \
   tests/test_application_log.py tests/test_bos_shim.py \
   tests/test_resume_figure_truth.py tests/test_shipped_loc_matches_engine.py 2>&1 | tail -1)

echo "== E10: engine repos =="
"$PY" - <<'PY'
import json
d=json.load(open("/home/ishanp/Documents/github/my-projects/federation/docs/audit/portfolio-measurements.json"))
print("repos:", len(d.get("repos") or {}), "measured_at:", d.get("measured_at"))
PY

echo "== E12: résumé density =="
(cd "$H/capabilities/identity/sub-systems/professional/scripts" && timeout 400 "$PY" lint_resumes.py 2>&1 | tail -2)
