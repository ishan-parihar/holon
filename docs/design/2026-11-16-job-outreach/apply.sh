#!/usr/bin/env bash
# Phase 0 repair for the career-pipeline FSM returning 0 in every phase.
#
# Fixes four defects that must be fixed together (see PHASE-0-PATCHES.md §1):
#   1. POOL_ROOT points at the deleted organism/ tree
#   2. JOB_ENGINE_ROOT / FREELANCE_ENGINE_ROOT carry a stale /ventures/ segment
#   3. scripts/decision_log.py runs a CLI at import, killing kb.py (both departments)
#   4. kb_query and fsm_phase_evidence cap at 200 of 571 items
#
# Idempotent. Backs up before the first change. Run from anywhere.
#
#   ./apply.sh                        # apply the repair, then verify
#   ./apply.sh --check                # verify only, change nothing
#   ./apply.sh --with-monitors        # also make the monitors able to fail

set -uo pipefail

HOLON="${HOLON_HOME:-/home/ishanp/holon}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENGINE="$HOLON/capabilities/infra/scripts/engine_lib.py"
SHIMS=(
  "$HOLON/departments/career-pipeline/scripts/decision_log.py"
  "$HOLON/departments/freelance-agency/scripts/decision_log.py"
)

CHECK_ONLY=0
WITH_MONITORS=0
for a in "$@"; do
  case "$a" in
    --check)        CHECK_ONLY=1 ;;
    --with-monitors) WITH_MONITORS=1 ;;
    -h|--help)      sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "unknown option: $a (try --help)" >&2; exit 2 ;;
  esac
done

fail() { printf 'FAIL  %s\n' "$*" >&2; exit 1; }
ok()   { printf '  ok  %s\n' "$*"; }

# ---------------------------------------------------------------- verify
verify() {
  local rc=0
  echo
  echo "== acceptance =="

  local out
  out=$(ENGINE_LIB_JOB_ROOT="$HOLON/departments/career-pipeline" \
        python3 "$ENGINE" phase-evidence --domain job --phase enrich 2>&1 | head -1)
  echo "  enrich: $out"
  case "$out" in *"enqueueable: 0 items"*) echo "  FAIL enrich still 0" >&2; rc=1 ;;
                  *) ok "enrich non-zero" ;; esac

  out=$(ENGINE_LIB_JOB_ROOT="$HOLON/departments/career-pipeline" \
        python3 "$ENGINE" check-invariants --domain job 2>&1 | head -1)
  echo "  invariants: $out"
  case "$out" in OK*) ok "invariants hold" ;; *) echo "  note: $out" >&2 ;; esac

  # the decision-log CLI must still work as a program
  out=$(python3 "$HOLON/departments/career-pipeline/scripts/decision_log.py" stats 2>&1 \
        | grep -oE 'Total decisions: [0-9]+' || true)
  if [[ -n "$out" ]]; then ok "decision_log CLI ($out)"
  else echo "  FAIL decision_log CLI broken" >&2; rc=1; fi

  # and the shim must import without running a CLI
  out=$(python3 -c "
import sys; sys.path.insert(0, '$HOLON/departments/career-pipeline/scripts')
import decision_log as d
print('OK' if hasattr(d,'DecisionLog') and len(d.DECISION_TYPES) else 'BROKEN')
" 2>&1 | tail -1)
  [[ "$out" == OK ]] && ok "shim imports cleanly" || { echo "  FAIL shim: $out" >&2; rc=1; }

  return $rc
}

echo "== phase 0 repair =="
echo "  instance : $HOLON"
[[ -w "$HOLON" ]] || fail "$HOLON is not writable by this user (read-only mount? see PHASE-0-PATCHES.md §6)"
[[ -f "$ENGINE" ]] || fail "engine not found: $ENGINE"
[[ -f "$HERE/decision_log.py.new" ]] || fail "missing artifact: $HERE/decision_log.py.new"
[[ -f "$HERE/engine_lib.patch" ]]     || fail "missing artifact: $HERE/engine_lib.patch"

if (( CHECK_ONLY )); then
  echo "  (--check: no changes will be made)"
  verify; exit $?
fi

# ---------------------------------------------------------------- backup
echo
echo "== backup =="
# A fixed suffix, taken once. A per-run timestamp would let a second run back up
# the ALREADY-PATCHED file, and that "rollback" copy would still contain the bug.
for f in "$ENGINE" "${SHIMS[@]}"; do
  [[ -f "$f" ]] || { echo "  skip (absent): $f"; continue; }
  if [[ -e "$f.bak-phase0" ]]; then
    ok "backup exists: $(basename "$f").bak-phase0"
  else
    cp -p "$f" "$f.bak-phase0" && ok "$(basename "$f") -> .bak-phase0"
  fi
done

# ---------------------------------------------------------------- patch 1: shim
echo
echo "== patch 1/2: import-safe decision_log shim =="
for s in "${SHIMS[@]}"; do
  [[ -f "$s" ]] || { echo "  skip (absent): $s"; continue; }
  if grep -q 'runpy.run_path' "$s" && ! grep -q 'holon_decision_log' "$s"; then
    install -m 0755 "$HERE/decision_log.py.new" "$s" && ok "replaced $(basename "$(dirname "$(dirname "$s")")")/scripts/decision_log.py"
  else
    ok "already import-safe: $s"
  fi
done

# ---------------------------------------------------------------- patch 2: engine
echo
echo "== patch 2/2: engine roots + query limits =="
if grep -q 'POOL_ROOT = CHECKOUT_ROOT / "organism"' "$ENGINE"; then
  if TMPDIR=/tmp patch -p0 --forward "$ENGINE" < "$HERE/engine_lib.patch" >/dev/null 2>&1; then
    ok "engine_lib.py patched"
  else
    fail "patch did not apply; restore with: cp $ENGINE.bak-phase0 $ENGINE"
  fi
else
  ok "engine_lib.py already patched"
fi

# ------------------------------------------------- patch 3: monitors (opt-in)
# Separate on purpose: the repair makes the pipeline work, this makes its silence
# visible. Apply the repair first, confirm 209, then harden.
if (( WITH_MONITORS )); then
  echo
  echo "== patch 3/3: monitors that can fail =="
  if grep -q 'def check_schedule' "$ENGINE"; then
    ok "engine_lib.py already has the monitor patch"
  elif TMPDIR=/tmp patch -p0 --forward "$ENGINE" \
        < "$HERE/engine_lib-monitors.patch" >/dev/null 2>&1; then
    ok "engine_lib.py monitors patched"
    echo "  phase-evidence now exits 2 (root missing) / 1 (phase dead) / 0"
    echo "  check-invariants now fails on an unreadable KB"
    echo "  new: check-schedule -- assert the live scheduler is dispatching"
  else
    fail "monitor patch did not apply; restore with: cp $ENGINE.bak-phase0 $ENGINE"
  fi
fi

# ---------------------------------------------------------------- verify
verify
rc=$?
echo
if (( rc == 0 )); then
  echo "== done =="
  echo "  Rollback: for f in $ENGINE $HOLON/departments/*/scripts/decision_log.py; do"
  echo "              cp $f.bak-phase0 $f; done"
else
  echo "== completed with failures ==" >&2
fi
exit $rc