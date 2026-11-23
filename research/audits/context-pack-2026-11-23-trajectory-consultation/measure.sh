#!/usr/bin/env bash
# Re-derives every figure in E-EVIDENCE.md, read-only.
#
# Sources live outside this repository, at the instance home (~/holon). Nothing here writes.
# Run from anywhere:  ./measure.sh
#
# Every figure the pack states is printed below with the command that produced it, so a reviewer
# can check a number against an artefact rather than against the pack's prose.

set -uo pipefail

REPO="/home/ishanp/Documents/github/my-projects/holon"
INST="/home/ishanp/holon"
LEDGER="$INST/departments/career-pipeline/data/applications.jsonl"
QUEUE="$INST/departments/career-pipeline/data/queue"
LOGBOOK="file:$INST/capabilities/logbook/store/logbook.db?immutable=1"
PROFILE="$INST/capabilities/identity/sub-systems/professional/data/candidate-profile.yaml"
FED="$REPO/../federation/docs"

hr() { printf '\n== %s ==\n' "$1"; }

hr "E1 · revenue position (logbook financial rows)"
python3 - "$LOGBOOK" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1], uri=True)
rows = list(c.execute(
    "select date, title from entries where entry_type='financial'"))
print(f"financial rows: {len(rows)}")
import re
inc = []
for d, t in rows:
    t = t or ""
    if re.search(r'\b(income|salary|revenue|invoice)\b', t, re.I) and "-" not in t.split("|")[1] \
       if "|" in t else False:
        inc.append((d, t))
print("income-like titles:", len(inc))
for d, t in inc[:10]:
    print("   ", d, "|", t[:70])
print("\nrunway reviews:")
for d, t, b in c.execute(
        "select date,title,body from entries where title like '%Runway%' order by date"):
    print(f"   {d} | {t}\n      {b[:300]}")
PY

hr "E2 · application ledger (earned submissions)"
python3 - "$LEDGER" <<'PY'
import json, sys, collections
rows = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
print("rows:", len(rows))
print("status:", dict(collections.Counter(r.get("status") for r in rows).most_common()))
sub = [r for r in rows if r.get("status") == "submitted"]
unearned = [r for r in sub if r.get("unearned_receipt")]
earned = [r for r in sub if not r.get("unearned_receipt")]
print(f"submitted={len(sub)}  unearned={len(unearned)}  EARNED={len(earned)}")
ts = sorted((r.get("at") or r.get("timestamp") or "") for r in earned if (r.get("at") or r.get("timestamp")))
print("earned by month:", dict(sorted(collections.Counter(t[:7] for t in ts).items())))
print("first earned:", ts[0] if ts else None)
print("last  earned:", ts[-1] if ts else None)
PY

hr "E3 · live lead queue"
python3 - "$QUEUE" <<'PY'
import json, sys, os
q = sys.argv[1]
r = json.load(open(os.path.join(q, "ranked.json")))
print("ranked.json:", {k: len(v) for k, v in r.items()},
      " total:", sum(len(v) for v in r.values()))
for f in ("noida-scored.json", "international-scored.json"):
    print(f, len(json.load(open(os.path.join(q, f)))))
PY
printf 'kb/items: '; ls -1 "$INST/departments/career-pipeline/kb/items" | wc -l

hr "E4 · logbook composition (the single-day backfill)"
python3 - "$LOGBOOK" <<'PY'
import sqlite3, sys
c = sqlite3.connect(sys.argv[1], uri=True)
print("entries:", c.execute("select count(*) from entries").fetchone()[0])
print("date range:", c.execute("select min(date), max(date) from entries").fetchone())
print("by reason:", list(c.execute(
    "select reason, count(*) from entries group by 1 order by 2 desc limit 3")))
print("created 2026-10-22:", c.execute(
    "select count(*) from entries where created_at like '2026-10-22%'").fetchone()[0])
print("created by month:", list(c.execute(
    "select substr(created_at,1,7), count(*) from entries group by 1 order by 1 desc limit 4")))
print("event date by month:", list(c.execute(
    "select substr(date,1,7), count(*) from entries group by 1 order by 1 desc limit 6")))
print("by channel:", list(c.execute(
    "select channel, count(*) from entries group by 1 order by 2 desc")))
print("by type:", list(c.execute(
    "select entry_type, count(*) from entries group by 1 order by 2 desc")))
print("body len avg/max:", c.execute(
    "select cast(avg(length(body)) as int), max(length(body)) from entries").fetchone())
print("by source:", list(c.execute("select source, count(*) from entries group by 1")))
PY

hr "E5 · identity model state (genome)"
# `genome find <kind>` currently exits non-zero on an unrelated lint error
# (`kind drive` declares keys the schema does not know), so this reads the entity
# store itself: goal-pipeline/<kind>/*.md, frontmatter `state:`. That is the
# authoritative store and does not depend on the broken subcommand.
for d in telos axes eros vectors initiatives drives; do
  printf '%-12s ' "$d"
  for f in "$REPO"/goal-pipeline/$d/*.md; do
    [ -e "$f" ] || continue
    sed -n 's/^state: *"\([^"]*\)".*/\1/p' "$f" | head -1
  done | sort | uniq -c | tr -s ' ' | tr '\n' ' '
  echo
done
printf 'vector standing per id:                '
for f in "$REPO"/goal-pipeline/vectors/*.md; do
  [ -e "$f" ] || continue
  printf '%s=%s ' "$(basename "$f" .md | cut -d- -f1)" "$(sed -n 's/^standing: *"\([^"]*\)".*/\1/p' "$f" | head -1)"
done; echo
printf 'axes with capacity/rate_metric/rate_target: '
grep -lE '^(capacity|rate_metric|rate_target):' "$REPO"/goal-pipeline/axes/*.md 2>/dev/null | wc -l
printf 'initiatives carrying a drive attribution:  '
grep -lE '^(drives|motivated-by):' "$REPO"/goal-pipeline/initiatives/*.md 2>/dev/null | wc -l
printf 'initiatives carrying a next_rung:          '
grep -lE '^next_rung:' "$REPO"/goal-pipeline/initiatives/*.md 2>/dev/null | wc -l

hr "E6 · sellable inventory"
grep -nE '^(  repos_total|  repos_public|  mcp_servers_built|  mcp_tools_total):' "$PROFILE"
grep -nE '^(    highest|    years_total|    years_as_infra_builder|    current_role):' "$PROFILE"
printf 'price bands ruled in OFFERINGS.md: '
grep -cE '^\*\*Recommended band: ' "$FED/OFFERINGS.md" 2>/dev/null || echo 0
printf 'bands set with no figure (blank):    '
grep -cE '^\*\*Recommended band: `\$______' "$FED/OFFERINGS.md" 2>/dev/null || echo 0
printf 'offers with NO band at all:          '
grep -cE '^\*\*No price band is set for Offer' "$FED/OFFERINGS.md" 2>/dev/null || echo 0

hr "E7 · market claim"
grep -nE 'primary pathway|confidence|0 items|AI agents \$|97M' "$FED/GOALS.md" 2>/dev/null | head -8

hr "E8 · pack size"
du -sh "$REPO/research/audits/context-pack-2026-11-23-trajectory-consultation" 2>/dev/null