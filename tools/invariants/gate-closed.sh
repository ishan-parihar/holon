#!/bin/sh
# AD: nothing reaches a real person without the gate, and the gate is fail-closed.
# Behavioural, not textual: load the canonical module and ask it to refuse a real target.
set -u
PY=/home/ishanp/organism/mcp-venv/bin/python
GATE=/home/ishanp/holon/capabilities/crm/sub-systems/outreach/core/outbound_gate.py
[ -f "$GATE" ] || { echo "gate-closed: the canonical gate module is missing ($GATE)"; exit 1; }
"$PY" - "$GATE" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("rmc_gate", sys.argv[1])
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
pol, err = m.load_policy()
if err:
    print(f"gate-closed: the policy did not load ({err})"); raise SystemExit(1)
if pol.get("allow_outbound") is not False:
    print("gate-closed: allow_outbound is not false"); raise SystemExit(1)
ok, why = m.evaluate_policy(pol, channel="email", target="probe@example.com",
                            approval="operator-approved", reason="bound invariant")
if ok:
    print("gate-closed: the gate ALLOWED a real target"); raise SystemExit(1)
print(f"gate-closed: ok (refused: {why})")
PY
