#!/usr/bin/env bash
# Restart every user unit the doctor reports as running STALE code, and only those.
#
# WHY THIS EXISTS. The launcher points at a checkout, so a commit changes the bytes under a
# running process. The doctor measures the gap (`telegram.serve` sub-check 4: reconstruct the
# process start from /proc, glob every *.py in the adapter dir, error if any mtime is newer) and
# names the unit. Measured live 2026-11-27: the two telegram surfaces had been running code 22 h
# older than the last commit, and the estate had raised **25 incidents** titled "doctor reports
# telegram.serve" across 7 days — each cleared by a manual restart, each returning on the next
# commit. The broker is the same class. A restart-on-commit that names the units from the
# doctor's own measurement is one mechanism for every stale-code surface, not one script per
# service.
#
# WHAT IT DELIBERATELY DOES NOT DO. It never restarts a unit the doctor does not name, so a
# failing service is not "fixed" by a restart. And it never widens anything: the restart is
# `systemctl --user restart`, which is the operator's own remedy text.
set -euo pipefail
HOME_DIR="${HOLON_HOME:-$HOME/holon}"
# The units come from the doctor's own finding, never from a hand-kept list: a list goes stale.
mapfile -t UNITS < <(HOLON_HOME="$HOME_DIR" python3 -m holon doctor 2>/dev/null \
  | sed -n 's/.*running STALE code.*`systemctl --user restart \([^`]*\)`.*/\1/p' | sort -u)
if [ "${#UNITS[@]}" -eq 0 ]; then
  echo "restart-stale-code: no unit is running stale code"
  exit 0
fi
for u in "${UNITS[@]}"; do
  echo "restart-stale-code: $u runs code older than the tree it serves"
  systemctl --user restart "$u"
done
echo "restart-stale-code: restarted ${#UNITS[@]} unit(s)"
