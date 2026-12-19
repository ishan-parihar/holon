# Phase 7 Cutover Runbook (Reversible `~/holon` → `~/holon-v2`)

This runbook performs a **side-by-side, fully reversible** cutover from the legacy single-repo
`~/holon` layout to the multi-repo Agentic-OS holding topology (`holding/`, `ventures/*`,
`services/*`, `plugins/*`, `var/db/*`).

> **Never mutate live `~/holon` in place.** Stage `~/holon-v2`, verify **`GO`** with
> `tools/phase7_cutover_check.py`, swap directories atomically, and keep `~/holon-legacy-backup`
> untouched for instant rollback.

---

## 1. Disk Reclamation (Pre-Flight)

On legacy hosts near capacity (Phase 2 dry-run measured `5.63%` free, `backups/` = `30.2 GB`,
`community-loo` = `669.93 MB`):

```sh
df -h ~/holon
du -sh ~/holon/backups/* | sort -h
# Retain latest verified backups, prune obsolete tarballs ONLY after confirming checksums:
# rm -rf ~/holon/backups/<oldest-verified-snapshot>
# Verify >= 15% free disk before proceeding.
```

---

## 2. Side-by-Side Migration into `~/holon-v2`

```sh
# 1. Dry-run preview (read-only)
python3 tools/phase2_migrate_topology.py --home ~/holon --kernel-repo .

# 2. Apply side-by-side staging into ~/holon-v2
python3 tools/phase2_migrate_topology.py --home ~/holon --kernel-repo . --target ~/holon-v2 --apply
```

Heavy media blobs (`> 5 MB`, e.g., `community-loo` 33 blobs) are routed to `var/media/<slug>/`
outside Git automatically.

---

## 3. Secrets, Chair Key, Permits & Inaugural Boardroom Pack

1. **Inspect flagged secret** in `~/holon/departments/oss-growth` (reported during Phase 2 dry-run).
   Rotate if real and store strictly outside Git (`~/.config/holon/` or env vars).
2. **Create out-of-repo Chair signing key** (`0600` permissions, never inside any repo):
   ```sh
   mkdir -p ~/.config/holon && chmod 700 ~/.config/holon
   head -c 32 /dev/urandom > ~/.config/holon/chair.key
   chmod 600 ~/.config/holon/chair.key
   ```
3. **Sign validated initial `EA-*` clauses** (fail-closed until signed):
   ```sh
   HOLON_HOME=~/holon-v2 python3 -m holon permit audit --all
   HOLON_HOME=~/holon-v2 python3 -m holon permit sign --venture <slug> --clause <EA-xxx> \
       --key-file ~/.config/holon/chair.key
   ```
4. **Install multi-harness instruction shims** (`AGENTS.md` + secondary pointer files):
   ```sh
   HOLON_HOME=~/holon-v2 python3 -m holon harness install-shims --all
   ```
5. **Generate first weekly Boardroom Pack & hold inaugural Board Meeting** (via `hermes-agent`):
   ```sh
   HOLON_HOME=~/holon-v2 python3 -m holon board pack
   HOLON_HOME=~/holon-v2 python3 -m holon board prompt latest
   ```

---

## 4. Run Go/No-Go Preflight Verifier

Repeat until exit code `0` (`CUTOVER VERDICT: GO`):

```sh
python3 tools/phase7_cutover_check.py --home ~/holon-v2 --kernel-repo . \
    --key-file ~/.config/holon/chair.key
```

---

## 5. Merge Re-Architecture Branches

> **Reminder for `project-genome`:** Preserve pre-existing dirty edits (`SKILL.md`,
> `references/docs/*.md`) — do not revert or overwrite them!

```sh
# In <workspace-root>/project-genome
git status
# Merge arch/phase2-federation -> main after review

# In <workspace-root>/holon
git status
# Merge arch/phase7-surfaces-cutover (includes Phases 0..7) -> main after review
```

---

## 6. Atomic Swap, Restart & SLO Watch

```sh
# Stop live user services cleanly
systemctl --user stop holon.service holon-web.service holon-telegram-dashboard.service

# Atomic directory swap (zero deletion)
mv ~/holon ~/holon-legacy-backup
mv ~/holon-v2 ~/holon

# Enable opt-in control-plane cycle ONLY when ready (`holon.toml`: [control_plane] enabled = true)
systemctl --user start holon.service holon-web.service holon-telegram-dashboard.service

# Immediate verification
python3 -m holon --home ~/holon doctor
python3 -m holon --home ~/holon harness status
```

**Watch window:**
- **24h:** verify `doctor` error count == 0, `disk.free >= 15%`, no `kernel_rollback` alerts,
  web command center panes (`board`, `objectives`, `permits`, `leverage`, `topology`) respond `< 2s`.
- **7-day:** confirm `BP-YYYY-WNN` pack generation, `evolution_ledger` N-ops triggers, and
  deduplicated `immune_incidents` keep operational slots unstarved.

### Instant 1-Command Rollback

```sh
systemctl --user stop holon.service holon-web.service holon-telegram-dashboard.service \
  && mv ~/holon ~/holon-v2-rollback && mv ~/holon-legacy-backup ~/holon \
  && systemctl --user start holon.service holon-web.service holon-telegram-dashboard.service
```

---

## 7. Post-Cutover Kernel Repo Cleanup Checklist

Execute **only after** verifying live parity in `~/holon/holding/` and `~/holon/plugins/lifeos/`:
- [ ] Remove repo `goal-pipeline/` (verified in `~/holon/holding/goal-pipeline/`)
- [ ] Remove repo `scripts/lifeos_*.py` and `tools/lifeos_*` (verified in `~/holon/plugins/lifeos/`)
- [ ] Untrack/clean stray `research/audits/SEND*.log` files
- [ ] Verify legacy `.tmp` / `.test-tmp/` cleanup

---

## 8. Re-Stamp Final Two `genome.W401` Docs (0 Errors, 0 Warnings)

```sh
genome verify --reviewed docs/ARCHITECTURE.md
genome verify --reviewed docs/TOOLS.md
python3 -m holon --home "$(mktemp -d)" lint --strict
```
