#!/usr/bin/env bash
# instance-autocommit.sh — hourly safety-net commit of the HOLON_HOME git surface.
#
# Loops every repo the topology declares (holding + ventures/* + services/* +
# plugins/* from $HOLON_HOME/holding/shared_registry.toml), runs a safety scan
# (secret patterns, >5 MB blobs, DB/env/key files) over what WOULD be staged,
# and commits clean diffs as `chore(v2): autocommit <ISO-ts>`. Never pushes.
# A repo that fails the safety scan is skipped with a logged warning — the
# autocommit is a snapshot, not a garbage truck.
#
# Installed copy lives at $HOLON_HOME/scripts/instance-autocommit.sh; the
# tracked template is adapters/systemd/instance-autocommit.sh in the kernel
# repo. Exit 0 always unless the script itself cannot run.

set -uo pipefail

HOLON_HOME="${HOLON_HOME:-$HOME/holon}"
REGISTRY="$HOLON_HOME/holding/shared_registry.toml"
LOG_TAG="instance-autocommit"
MAX_BLOB_BYTES=$((5 * 1024 * 1024))

log() { echo "[$LOG_TAG] $*"; }

# Secret-ish ERE patterns scanned over staged-CANDIDATE contents.
SECRET_RES=(
  'AKIA[0-9A-Z]{16}'
  'BEGIN [A-Z ]*PRIVATE KEY'
  'TELEGRAM_BOT_TOKEN=[0-9]+:'
  'sk-[A-Za-z0-9_-]{20,}'
  'ghp_[A-Za-z0-9]{30,}'
  'xox[baprs]-[A-Za-z0-9-]{10,}'
  '(api[_-]?key|secret|token|password)["'"'"' ]*[:=]["'"'"' ]*[A-Za-z0-9_/+.-]{16,}'
)

# ERE filename patterns that must never be staged even if content looks clean.
DENY_FILE_RES=(
  '\.env(\.|$)'
  '\.pem$'
  '\.key$'
  'id_rsa'
  '\.sqlite3?$'
  '\.db$'
  '\.db-wal$'
  '\.db-shm$'
  'web_auth\.json$'
  'secret'
  'token'
)

repo_list() {
  # Emit repo root paths: holding first, then registry-declared slugs.
  echo "$HOLON_HOME/holding"
  [ -f "$REGISTRY" ] || return 0
  HOLON_HOME="$HOLON_HOME" REGISTRY="$REGISTRY" python3 - <<'PY'
import os, tomllib, pathlib
reg = tomllib.loads(pathlib.Path(os.environ["REGISTRY"]).read_text())
root = pathlib.Path(os.environ["HOLON_HOME"])
for plane in ("ventures", "services", "plugins"):
    for slug in reg.get("registry", {}).get(plane, []):
        print(root / plane / slug)
PY
}

# Candidate paths = modified tracked + untracked-but-not-ignored, NUL-safe.
candidates() {
  git -C "$1" ls-files -m -o --exclude-standard -z
}

safety_scan() {
  # $1 = repo root. Returns 0 clean, 1 flagged. Scans only what `git add -A`
  # would stage.
  local repo="$1" rel path size re
  local -a files=()
  while IFS= read -r -d '' rel; do files+=("$rel"); done < <(candidates "$repo")
  [ "${#files[@]}" -eq 0 ] && return 0

  for rel in "${files[@]}"; do
    for re in "${DENY_FILE_RES[@]}"; do
      if printf '%s' "$rel" | grep -Eq "$re"; then
        log "SKIP $repo — denied filename pattern '$re' matches $rel"
        return 1
      fi
    done
  done

  for rel in "${files[@]}"; do
    path="$repo/$rel"
    [ -f "$path" ] && [ ! -L "$path" ] || continue
    size=$(stat -c %s "$path" 2>/dev/null || echo 0)
    if [ "$size" -gt "$MAX_BLOB_BYTES" ]; then
      log "SKIP $repo — blob >5MB: $rel (${size}B)"
      return 1
    fi
    # content scan on text-ish files only (<1MB, grep -I skips binary/NUL content)
    if [ "$size" -lt 1048576 ] && grep -Iq . "$path" 2>/dev/null; then
      for re in "${SECRET_RES[@]}"; do
        if grep -Eq "$re" "$path" 2>/dev/null; then
          log "SKIP $repo — secret pattern '$re' in $rel"
          return 1
        fi
      done
    fi
  done
  return 0
}

committed=0; skipped=0; clean=0
while IFS= read -r repo; do
  [ -d "$repo/.git" ] || [ -f "$repo/.git" ] || { log "skip $repo (not a git repo)"; continue; }
  if [ -z "$(git -C "$repo" status --porcelain 2>/dev/null)" ]; then
    clean=$((clean+1)); continue
  fi
  if ! safety_scan "$repo"; then
    skipped=$((skipped+1)); continue
  fi
  git -C "$repo" add -A
  if git -C "$repo" diff --cached --quiet; then
    clean=$((clean+1)); continue
  fi
  ts=$(date -u +%Y-%m-%dT%H:%M:%SZ)
  if git -C "$repo" commit -q -m "chore(v2): autocommit $ts"; then
    committed=$((committed+1)); log "committed $repo"
  else
    skipped=$((skipped+1)); log "WARN commit failed in $repo (left staged)"
  fi
done < <(repo_list)

log "done: $committed committed, $skipped skipped (safety), $clean already clean"
exit 0
