"""Life-OS Phase 3 migration engine.

Plan → apply → verify. The plan is computed purely from the cached row dumps, so
it is deterministic and auditable before anything is written; the apply step is
paced at Notion's documented rate limit, checkpointed per page so an interrupted
run resumes; every page's changes are sent as ONE PATCH (one API call per row,
not one per property).

Subcommands:
  plan [--json]        compute _kernel/plan.json and print a summary
  apply [--jobs a,b]   apply the plan (checkpointed)
  verify               re-query live counts and compare against the expectation
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import threading
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze import load, sv  # noqa: E402
from notion_client import Checkpoint, patch  # noqa: E402

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PLAN_PATH = os.path.join(ROOT, "_kernel", "plan.json")
PROFILE_IDS_PATH = os.path.join(ROOT, "_kernel", "profile_ids.json")
CKPT = os.path.join(ROOT, "_kernel", "checkpoints")

DS = {
    "Profile": "38dc18ce-5aab-8017-a266-000bb4e8dc30",
    "Trajectory": "38dc18ce-5aab-80a9-8913-000b1ef8286a",
    "Logbook": "a1769af1-3ab6-4f77-bbd0-57f920c62311",
    "Synthesis": "2acc18ce-5aab-80e8-984d-000b92fd6b9c",
    "Atlas": "581a7a3f-9068-4c8d-bd80-fce24ca83e21",
    "Cadence": "3f5d06e3-5f2b-42df-91c5-7c77ccff3cb9",
}

LOGBOOK_TYPE_MAP = {
    "Financial": "Money",
    "Relational": "Interaction",
    "Subjective": "Mind",
    "Systemic": "System",
    "Strategic": "Work",
}
TRAJ_STATUS_MAP = {"Cancelled": "Dropped", "Future": "Backlog", "Ideation": "Inbox"}
TRAJ_PRIORITY_MAP = {"Critical": "P1", "High": "P2", "Medium": "P3", "Low": "P4"}

# The 13 untyped Trajectory rows that are NOT contacts. Typed by sibling structure
# and title semantics (see _kernel/intent.md A4).
TRAJ_TYPE_13 = {
    "38dc18ce-5aab-8154-b8f6-f3bfc6d95001": "Annual-Goal",   # sibling 'Develop Profitable EAs' is Annual-Goal
    "38dc18ce-5aab-81c2-b0af-e156d0e0aa55": "Annual-Goal",   # same rung under 'Get 10k Cashflow per month'
    "38dc18ce-5aab-8195-b5db-fa4223424570": "Quarterly-Goal",  # title names Q3 2028
    "38dc18ce-5aab-81b2-8488-cdd2d44c239e": "Project",       # 'Build the AI Agent OS'
    "38dc18ce-5aab-81a1-abe3-e66250d39df0": "Project",
    "38dc18ce-5aab-81c4-a741-d54fe8cd5b6a": "Project",
    "38dc18ce-5aab-81b6-a0fb-f604ea06d42b": "Project",
    "38dc18ce-5aab-81f4-8c1f-c21f582e3025": "Content",       # narrative-thesis section
    "38dc18ce-5aab-81a6-af0c-dc2c64917dec": "Content",
    "38dc18ce-5aab-81ea-a87d-fefde9232ebd": "Content",
    "38dc18ce-5aab-81a7-baaa-e62ac0a61588": "Content",
    "38dc18ce-5aab-8168-aa57-cf38d5985131": "Content",
    "38dc18ce-5aab-8131-954d-d1a90e648f21": "Campaign",      # matches compass sibling 'Establish HoloOS as a research field'
}

SYSTEM_AREA_KEY = {
    "quant-finance": "area-quant-finance",
    "job-engine": "area-job-engine",
    "design-aesthetics": "area-design-aesthetics",
    "freelance-engine": "area-freelance-engine",
    "compass": "area-lifeos",
    "forge": "area-lifeos",
}
CAMPAIGN_PREFIX_AREA_KEY = {
    "content": "area-content",
    "job": "area-job-engine",
    "freelance": "area-freelance-engine",
    "da": "area-design-aesthetics",
    "quant-finance": "area-quant-finance",
    "ai-infra": "area-ai-consulting",
    "pb": "area-content",
    "loo": "area-content",
}
LOGBOOK_AREA_BY_TYPE = {
    "Money": "area-finance",
    "Diet": "area-health",
    "Body": "area-health",
    "Mind": "area-mind",
    "Interaction": "area-relationships",
    "System": "area-lifeos",
}

# High-confidence keyword map for Logbook rows whose Type does not imply an Area.
# Deliberately EXCLUDES entertainment/media consumption (reels, anime, gaming, videos,
# series) - those titles carry no reliable life-domain signal and are left unlinked.
LOGBOOK_LEXICAL = [
    ("area-quant-finance", r"\b(trading|backtest|backtesting|quant|intraday)\b"),
    ("area-finance", r"\b(money|cash|salary|payment|purchased?|spent|spend|bought|invest\w*|revenue|invoice|expense|rent|subscription|budget|crypto)\b"),
    ("area-job-engine", r"\b(job application|resume|interview|recruiter|hiring|onboarding|offer letter|career)\b"),
    ("area-freelance-engine", r"\b(freelance|client call|client meeting|proposal|contract)\b"),
    ("area-ai-consulting", r"\b(ai consulting|ai-consulting|consulting session|paid client)\b"),
    ("area-design-aesthetics", r"\b(design|aesthetic|figma|typography|css|layout|logo|render|ui/ux|visual design)\b"),
    ("area-content", r"\b(content|blog|essay|article|substack|newsletter|youtube|carousel|postiz|publishing|video edit\w*|copywriting|thumbnail|hook|script|reel script|shoot reel)\b"),
    ("area-research-engine", r"\b(research|paper|arxiv|literature|survey|sourcehound|benchmark|reading list|assignment|ignou|exam|course|study|learning)\b"),
    ("area-mind", r"\b(meditat\w*|journal|mind|mood|reflect\w*|introspect\w*|brain|focus session|deep work|cognitive|shadow work)\b"),
    ("area-spirit", r"\b(spiritual|integral|meaning|purpose work|law of one|devotion|temple|pooja)\b"),
    ("area-health", r"\b(sleep|nap|workout|walk|gym|jog|yoga|swim|stretch|food|meal|coffee|tea|breakfast|dinner|lunch|water|hydrate|weight|exercise|fitness|recover|physio|dentist|doctor)\b"),
    ("area-relationships", r"\b(socializ\w*|family|friend|meeting|phone call|chat|party|guest|relative|cousin|brother|sister|picnic|visit|hangout|date)\b"),
    ("area-self-mastery", r"\b(discipline|habit|routine|self-improv\w*|skill practice)\b"),
    ("area-collective-development", r"\b(community session|cohort|mastermind|group session)\b"),
    ("area-infrastructure-sovereignty", r"\b(infrastructure|self-host\w*|vps|domain setup|email setup|password manager|backup|tool stack|server setup)\b"),
    ("area-capital-leverage", r"\b(capital|leverage|equity|investor|valuation)\b"),
    ("area-strategic-intelligence", r"\b(strateg\w*|competitive|positioning|market research|narrative|wedge)\b"),
    ("area-lifeos", r"\b(work|code|coding|build|deploy\w*|agent|mcp|notion|api|server|automation|n8n|obsidian|website|webdev|web dev|frontend|fullstack|backend|database|repository|git|debug\w*|scripting|testing)\b"),
]
ENTERTAINMENT_ONLY = re.compile(
    r"^(reels?|anime|videos?|series|gaming|movies?|film|netflix|music|songs?|podcasts?|comics?|manga|reading)\b", re.I)

# Extended Synthesis classification (user-approved): the literal rule ('Insight:'/
# 'Lesson:' prefix, URL/Quote body) matches 0 of 797 live rows, so the rule is
# extended along the same axes - a distilled decision is an Insight, a title that
# names a kept artefact is a Reference, everything else stays a Note.
SYN_INSIGHT = re.compile(r"^\s*(Decision|Insight|Lesson)\s*:", re.I)
SYN_REFERENCE = re.compile(
    r"\b(report|analysis|framework|system|collection|repository|repo|portfolio|accounts?|"
    r"site|website|dashboard|guide|dossier|whitepaper|source|newsletter|mapping|directory|"
    r"catalog|registry|blueprint|specification|playbook|wiki|binary|graph|protocol|"
    r"investigation|infrastructure|review)\b", re.I)


def SYNTH_TYPE_RULE(row):
    title = (row["title"] or "").strip()
    body = (sv(row["props"], "Raw Content") or "")
    url = sv(row["props"], "Source URL")
    if SYN_INSIGHT.match(title) or SYN_INSIGHT.match(body):
        return "Insight"
    if url or re.search(r"https?://", title + " " + body):
        return "Reference"
    if SYN_REFERENCE.search(title):
        return "Reference"
    return "Note"

# High-confidence lexical Area rule for Trajectory rows whose System is 'human'
# or unknown. Ordered: first match wins. Keyed by Area key.
TRAJ_LEXICAL = [
    ("area-quant-finance", r"\b(quant|trading|backtest|option|intraday|algo(strategy|rithmic)?|rn intraday)\b"),
    ("area-finance", r"\b(cashflow|money|income|revenue|runway|investing|savings|spending|financial|net.?worth|burn rate|payments)\b"),
    ("area-job-engine", r"\b(job|career|resume|cv|interview|application|hiring|recruiter|employer|role|offer|onboarding)\b"),
    ("area-freelance-engine", r"\b(freelance|client pipeline|scoring pipeline|client landing|consulting gig|sow)\b"),
    ("area-ai-consulting", r"\b(ai consulting|ai-consulting|architecture consulting|paid engagement|client work|mcp consulting)\b"),
    ("area-design-aesthetics", r"\b(design|aesthetic|typography|layout|css|figma|logo|visual|render|ui)\b"),
    ("area-content", r"\b(content|essay|blog|substack|article|thread|newsletter|youtube|reel|carousel|publishing|postiz|hook|copy)\b"),
    ("area-research-engine", r"\b(research|paper|study|ar?v?ix|literature|survey|benchmark report|sourcehound|scrap(e|ing))\b"),
    ("area-mind", r"\b(mind|cognition|meditat(e|ion)|journal|emotional|introspect|reflection|psycholog|shadow|therapy session)\b"),
    ("area-spirit", r"\b(spirit|spiritual|integral|meaning|purpose|law of one|metaphysic|conscience|devotion)\b"),
    ("area-health", r"\b(health|sleep|nutrition|diet|fitness|workout|gym|body|recovery|walk|physio)\b"),
    ("area-relationships", r"\b(family|friend|relationship|relatives|community tie|mentor|reconnect|socialize|acquaint)\b"),
    ("area-collective-development", r"\b(community|collective|group|cohort|mastermind|network growth|belonging)\b"),
    ("area-capital-leverage", r"\b(capital|leverage|equity|ownership|entity|portfolio company|valuation|runway raise|investor)\b"),
    ("area-infrastructure-sovereignty", r"\b(infrastructure|sovereign|self.?host|vps|domain|email system|password|backup|tool stack)\b"),
    ("area-strategic-intelligence", r"\b(strateg(y|ic)|Competitive|positioning|narrative|wedge|moat|market intelligence|reconnaissance)\b"),
    ("area-self-mastery", r"\b(self.?master|discipline|habit|trait|capacity|skill building|learning path|growth edge)\b"),
    ("area-relational-ecosystem", r"\b(relational ecosystem|allies|influence|stakeholders|introduction|warm intro)\b"),
    ("area-lifeos", r"\b(lifeos|notion|mcp|agent infra|holon|schema|dashboard|automation|n8n|airtable|worker|cli)\b"),
]

CLINICAL_TITLE = re.compile(
    r"(symptom[- ]?log|physiological log|mood[- ]snapshot|diagnos|dermat|infection|psychiatr|"
    r"bipolar|blood test|prescription|therapy session|medication|medical record|"
    r"depression session|anxiety disorder)", re.I)


# --------------------------------------------------------------------------- helpers
def slugify(text: str, limit: int = 56) -> str:
    s = (text or "").strip().lower()
    s = re.sub(r"['\u2019\"`]", "", s)
    s = re.sub(r"[^a-z0-9]+", "-", s)
    s = re.sub(r"-{2,}", "-", s).strip("-")
    if len(s) > limit:
        s = s[:limit].rstrip("-")
    return s


def first_sentence(text: str, limit: int = 200) -> str:
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return ""
    # Prefer a sentence break; otherwise take the whole (truncated) string.
    m = re.match(r"^(.*?[.!?])(\s|$)", t)
    out = (m.group(1) if m else t).strip()
    if len(out) > limit:
        out = out[:limit].rstrip() + "…"
    return out


def rt(value: str):
    return {"rich_text": [{"type": "text", "text": {"content": value}}]}


def sel(name):
    return {"select": {"name": name}}


def stat(name):
    return {"status": {"name": name}}


def rel(ids):
    return {"relation": [{"id": i} for i in ids]}


def msel(names):
    return {"multi_select": [{"name": n} for n in names]}


def build_plan():
    prof = load("Profile")
    traj = load("Trajectory")
    log = load("Logbook")
    syn = load("Synthesis")
    ctx = load("Context_A")

    area_by_key = {}
    for r in prof:
        k = sv(r["props"], "Key")
        if k:
            area_by_key[k] = r["id"]

    untyped_traj = [r for r in traj if not sv(r["props"], "Type")]
    atlas_by_title = defaultdict(list)
    for r in ctx:
        atlas_by_title[r["title"]].append(r)

    plan = defaultdict(dict)   # page_id -> {"jobs": set(), "props": {}}
    meta = {"counts": defaultdict(dict), "notes": []}

    def add(dblabel, page_id, job, props):
        entry = plan[page_id]
        entry.setdefault("jobs", set()).add(job)
        entry.setdefault("props", {})
        merged = entry["props"]
        for k, v in props.items():
            merged[k] = v
        entry["db"] = dblabel
        meta["counts"][job][dblabel] = meta["counts"][job].get(dblabel, 0) + 1

    # ============================================================ 3.1 Logbook Type
    for r in log:
        cur = sv(r["props"], "Type")
        title = r["title"] or ""
        if cur in LOGBOOK_TYPE_MAP:
            new = LOGBOOK_TYPE_MAP[cur]
        elif cur is None:
            low = title.lower()
            if "physiological log" in low:
                new = "Body"
            elif "nutrition log" in low:
                new = "Diet"
            elif "activity log" in low:
                new = "Activity"
            elif "subjective log" in low:
                new = "Mind"
            elif low.startswith("work -") or low.startswith("work -"):
                new = "Work"
            elif "anime" in low:
                new = "Activity"
            else:
                new = None
        else:
            new = None
        if new and new != cur:
            add("Logbook", r["id"], "logbook_type", {"Type": sel(new)})

    # ============================================================ 3.4 Logbook sealing
    sealed = 0
    for r in log:
        cur = sv(r["props"], "Type")
        will_be = LOGBOOK_TYPE_MAP.get(cur, cur)
        title = r["title"] or ""
        content = sv(r["props"], "Content") or ""
        hit = CLINICAL_TITLE.search(title) or (CLINICAL_TITLE.search(content) and len(content) < 120)
        if will_be == "Body" or hit:
            add("Logbook", r["id"], "logbook_seal", {"Access": sel("Sealed")})
            sealed += 1
    meta["notes"].append(f"logbook_seal targets: {sealed} rows (clinical title/content markers)")

    # ============================================================ 3.2 Trajectory Status
    for r in traj:
        cur = sv(r["props"], "Status")
        if cur in TRAJ_STATUS_MAP:
            add("Trajectory", r["id"], "traj_status", {"Status": stat(TRAJ_STATUS_MAP[cur])})

    # ============================================================ 3.3 Trajectory Priority
    for r in traj:
        cur = sv(r["props"], "Priority")
        if cur in TRAJ_PRIORITY_MAP:
            add("Trajectory", r["id"], "traj_priority", {"Priority": sel(TRAJ_PRIORITY_MAP[cur])})

    # ============================================================ 3.7 the 13 intent rows
    for r in untyped_traj:
        if r["id"] in TRAJ_TYPE_13:
            add("Trajectory", r["id"], "traj_type13", {"Type": sel(TRAJ_TYPE_13[r["id"]])})

    # ============================================================ 3.8 Atlas re-link + drop
    mapped = []
    for r in untyped_traj:
        hits = atlas_by_title.get(r["title"], [])
        if hits:
            mapped.append((r, hits[0]))
    for r, counterpart in mapped:
        # re-link: drop the Trajectory original, point it at its Atlas counterpart
        add("Trajectory", r["id"], "atlas_drop", {
            "Status": stat("Dropped"),
            "Involves": rel([counterpart["id"]]),
        })
        # rebuild the Atlas-side hierarchy from the Trajectory tree
        par_ids = sv(r["props"], "Parent") or []
        ch_ids = sv(r["props"], "Children") or []
        props = {"Status": sel("Active"), "Access": sel("Shared")}
        if par_ids:
            up = atlas_by_title.get({x["id"]: x["title"] for x in traj}.get(par_ids[0], ""), [])
            if up:
                props["Parent"] = rel([up[0]["id"]])
        if ch_ids:
            tmap = {x["id"]: x["title"] for x in traj}
            kids = [atlas_by_title[tmap[c]][0]["id"] for c in ch_ids if tmap.get(c) in atlas_by_title]
            if kids:
                props["Children"] = rel(kids)
        add("Atlas", counterpart["id"], "atlas_relink", props)
    meta["notes"].append(f"atlas: {len(mapped)} of {len(untyped_traj)} untyped Trajectory rows have an "
                         f"Atlas counterpart; {len(untyped_traj)-len(mapped)} are non-contacts (typed in Trajectory)")

    # ============================================================ 3.9 Profile copies
    profile_copies = []
    copy_by_traj = {}
    for r in traj:
        t = sv(r["props"], "Type")
        if t in ("Value", "Purpose", "Identity-Statement", "Vision-Statement"):
            psem, prefix = {"Value": (["Value"], "val"), "Purpose": (["Purpose"], "purpose"),
                            "Identity-Statement": (["Identity"], "identity"),
                            "Vision-Statement": (["Vision"], "vision")}[t]
            old_key = sv(r["props"], "Key") or ""
            base = old_key.split(":", 1)[-1] if old_key else slugify(r["title"])
            base = re.sub(r"\(.*\)$", "", base).strip("-") or slugify(r["title"])
            key = f"{prefix}-{base}" if not base.startswith(prefix + "-") else base
            copy_by_traj[r["id"]] = key
            profile_copies.append({
                "traj_id": r["id"], "Name": r["title"], "Key": key,
                "Summary": first_sentence(sv(r["props"], "Description") or r["title"]),
                "Type": psem, "Status": "Active", "Access": "Shared",
                "traj_key": old_key,
            })
    meta["profile_copies"] = profile_copies
    meta["notes"].append(f"profile_copies: {len(profile_copies)} rows to create "
                         f"(Value={sum(1 for c in profile_copies if c['Type']==['Value'])})")

    # ============================================================ 3.10 Synthesis Priority
    # The old scale (Critical/High/Medium/Low) is retired in Phase 4, but it cannot be
    # removed before its 45 rows are remapped to the shared P1-P4 scale.
    for r in syn:
        cur = sv(r["props"], "Priority")
        if cur in TRAJ_PRIORITY_MAP:
            add("Synthesis", r["id"], "syn_priority", {"Priority": sel(TRAJ_PRIORITY_MAP[cur])})

    # ============================================================ 3.9 backfills
    # Key slugs (deterministic, collision-suffixed in page-id order)
    def slug_keys(rows, prefix, use_date=False):
        used = Counter()
        out = {}
        for r in sorted(rows, key=lambda x: x["id"]):
            if sv(r["props"], "Key"):
                continue
            date = (sv(r["props"], "Date") or "")[:10].replace("-", "")
            stem = slugify(r["title"])
            if use_date and date:
                stem = f"{date}-{stem}" if stem else date
            if not stem:
                stem = r["id"].replace("-", "")[:12]
            k = f"{prefix}-{stem}"
            if k in used:
                k = f"{k}-{r['id'][:6]}"
            used[k] += 1
            out[r["id"]] = k
        return out

    traj_keys = slug_keys(traj, "traj")
    log_keys = slug_keys(log, "log", use_date=True)
    syn_keys = slug_keys(syn, "syn")
    ctx_keys = slug_keys(ctx, "atlas")

    for r in traj:
        pid = r["id"]
        props = {}
        k = traj_keys.get(pid)
        if k:
            props["Key"] = rt(k)
        summ = first_sentence(sv(r["props"], "Description") or "")
        if not summ:
            summ = first_sentence(r["title"] or "")
        if summ:
            props["Summary"] = rt(summ)
        sysv = sv(r["props"], "System") or ""
        owner = "Agent" if sysv in ("forge", "campaigns", "compass") else "Me"
        props["Owner"] = sel(owner)
        # The Profile copies take over these rows; the originals are kept but dropped.
        if any(c["traj_id"] == pid for c in profile_copies):
            props["Status"] = stat("Dropped")
            # One thing, one key: the original's source-prefixed key is replaced by the
            # canonical Profile key so a key lookup resolves to the same identifier in
            # both databases.
            if pid in copy_by_traj and sv(r["props"], "Key") != copy_by_traj[pid]:
                props["Key"] = rt(copy_by_traj[pid])
        # Area
        akey = SYSTEM_AREA_KEY.get(sysv)
        if not akey and sysv == "campaigns":
            key = sv(r["props"], "Key") or ""
            for pfx, ak in CAMPAIGN_PREFIX_AREA_KEY.items():
                if key.startswith(f"campaigns:{pfx}-") or key.startswith(f"campaigns:{pfx}:"):
                    akey = ak
                    break
        if not akey and sysv in ("human", ""):
            text = (r["title"] or "") + " " + (sv(r["props"], "Description") or "")
            for ak, pat in TRAJ_LEXICAL:
                if re.search(pat, text, re.I):
                    akey = ak
                    break
        if akey and akey in area_by_key:
            props["Area"] = rel([area_by_key[akey]])
        # Serves: link Goals/Projects/Campaigns to Profile Values (needs the created ids)
        if props:
            add("Trajectory", pid, "backfill_traj", props)

    # ---- Serves: Profile Values <- Trajectory intent (lexical, evidence-based)
    profile_ids = {}
    if os.path.exists(PROFILE_IDS_PATH):
        with open(PROFILE_IDS_PATH, "r", encoding="utf-8") as fh:
            profile_ids = json.load(fh)
    serves_hits = 0
    if profile_ids:
        value_rows = [c for c in profile_copies if c["Type"] == ["Value"]]
        for r in traj:
            if sv(r["props"], "Type") not in ("Annual-Goal", "Quarterly-Goal", "Project", "Campaign"):
                continue
            title = (r["title"] or "").lower()
            hits = []
            for c in value_rows:
                name = c["Name"].lower()
                if len(name) >= 4 and re.search(rf"\b{re.escape(name)}\b", title):
                    pid = profile_ids.get(c["traj_id"])
                    if pid:
                        hits.append(pid)
            if hits:
                add("Trajectory", r["id"], "backfill_serves", {"Serves": rel(hits)})
                serves_hits += 1
    meta["notes"].append(f"serves: {serves_hits} Trajectory intent rows linked to Profile Values "
                         f"(profile ids available: {bool(profile_ids)})")

    for r in log:
        pid = r["id"]
        props = {}
        k = log_keys.get(pid)
        if k:
            props["Key"] = rt(k)
        summ = first_sentence(sv(r["props"], "Content") or "")
        if not summ:
            summ = first_sentence(r["title"] or "")
        if summ:
            props["Summary"] = rt(summ)
        cur_type = sv(r["props"], "Type")
        akey = LOGBOOK_AREA_BY_TYPE.get(LOGBOOK_TYPE_MAP.get(cur_type, cur_type))
        if not akey:
            title = (r["title"] or "").strip()
            content = (sv(r["props"], "Content") or "")
            # Entertainment-only titles carry no reliable domain signal: leave unlinked.
            if not ENTERTAINMENT_ONLY.match(title):
                text = title + " " + content
                m = re.match(r"^work\s*[-=]\s*(.+)$", title, re.I)
                if m:
                    # 'work - X': let X decide the area; if X is ambiguous, leave unlinked.
                    text = m.group(1) + " " + content
                    for ak, pat in LOGBOOK_LEXICAL:
                        if re.search(pat, text, re.I):
                            akey = ak
                            break
                else:
                    for ak, pat in LOGBOOK_LEXICAL:
                        if re.search(pat, text, re.I):
                            akey = ak
                            break
        if not akey and r["title"] and "web quality audit" in r["title"].lower():
            akey = "area-lifeos"
        if akey and akey in area_by_key:
            props["Area"] = rel([area_by_key[akey]])
        if props:
            add("Logbook", pid, "backfill_log", props)

    for r in syn:
        pid = r["id"]
        props = {}
        cur_type = sv(r["props"], "Type")
        new_type = SYNTH_TYPE_RULE(r)
        if new_type and new_type != cur_type:
            props["Type"] = sel(new_type)
        k = syn_keys.get(pid)
        if k:
            props["Key"] = rt(k)
        summ = first_sentence(sv(r["props"], "Raw Content") or "")
        if not summ:
            summ = first_sentence(r["title"] or "")
        if summ:
            props["Summary"] = rt(summ)
        if props:
            add("Synthesis", pid, "backfill_syn", props)

    for r in ctx:
        pid = r["id"]
        props = {}
        k = ctx_keys.get(pid)
        if k:
            props["Key"] = rt(k)
        summ = first_sentence(sv(r["props"], "Summary") or "")
        if not summ:
            summ = first_sentence(r["title"] or "")
        if summ:
            props["Summary"] = rt(summ)
        if props:
            add("Atlas", pid, "backfill_atlas", props)

    out = {
        "pages": [{"id": pid, "db": e["db"], "jobs": sorted(e["jobs"]),
                   "props": e["props"]} for pid, e in sorted(plan.items())],
        "counts": {k: dict(v) for k, v in meta["counts"].items()},
        "profile_copies": profile_copies,
        "notes": meta["notes"],
        "total_pages": len(plan),
    }
    return out


def print_plan(pl):
    print(f"TOTAL PAGES TO PATCH: {pl['total_pages']}")
    print(f"PROFILE ROWS TO CREATE: {len(pl['profile_copies'])}")
    print("\nPer-job targeted page counts:")
    for job, per_db in sorted(pl["counts"].items()):
        print(f"  {job:18} " + "  ".join(f"{k}={v}" for k, v in sorted(per_db.items())))
    print("\nNotes:")
    for n in pl["notes"]:
        print(f"  - {n}")

    # Area coverage
    print("\nArea coverage by database (pages receiving an Area relation):")
    area_by_db = Counter()
    area_keys = Counter()
    for p in pl["pages"]:
        if "Area" in p["props"]:
            area_by_db[p["db"]] += 1
            for relitem in p["props"]["Area"]["relation"]:
                area_keys[relitem["id"][:8]] += 1
    for db, n in sorted(area_by_db.items()):
        print(f"  {db:12} {n}")
    print("\nSeal targets (Access=Sealed):")
    seals = [p for p in pl["pages"] if "Access" in p["props"]
             and p["props"]["Access"]["select"]["name"] == "Sealed"]
    titles = {r["id"]: r["title"] for r in load("Logbook")}
    types = {r["id"]: sv(r["props"], "Type") for r in load("Logbook")}
    for p in seals:
        t = titles.get(p["id"], "")
        print(f"  {p['id'][:8]} type={types.get(p['id'])!s:12} | {t[:78]!r}")

    print("\nSample patches:")
    for p in pl["pages"][:4]:
        print(f"  [{p['db']}] {p['id']} jobs={p['jobs']}")
        print(json.dumps(p["props"], ensure_ascii=False)[:400])
    print("\nPROFILE COPIES:")
    for c in pl["profile_copies"]:
        print(f"  {c['Key']:28} {str(c['Type']):12} <- {c['traj_key']!r} | {c['Name']!r}")


def apply_plan(pl, jobs=None, workers: int = 5):
    """Apply the plan concurrently.

    Each page is ONE PATCH carrying every property change for that row, so the
    request count is the row count, not the property count. A global rate limiter
    (notion_client.LIMITER) caps request starts at ~2.8/s across all workers, which
    is below Notion's documented 3/s average while hiding per-request latency.
    """
    from concurrent.futures import ThreadPoolExecutor

    ckpt = Checkpoint(os.path.join(CKPT, "migrate.json"))
    todo = []
    skipped = 0
    for p in pl["pages"]:
        if jobs and not (set(p["jobs"]) & set(jobs)):
            continue
        if ckpt.skip(p["id"]):
            skipped += 1
            continue
        todo.append(p)
    print(f"to apply: {len(todo)}  (skipped {skipped} already-done)", flush=True)

    state = {"n": 0, "failed": []}
    lock = threading.Lock()

    def work(p):
        try:
            patch(f"/v1/pages/{p['id']}", {"properties": p["props"]})
            ckpt.mark(p["id"])
            with lock:
                state["n"] += 1
                if state["n"] % 200 == 0:
                    print(f"  ... {state['n']}/{len(todo)} patched "
                          f"({len(state['failed'])} failed)", flush=True)
        except Exception as exc:  # noqa: BLE001
            ckpt.mark(p["id"], str(exc)[:200])
            with lock:
                state["failed"].append((p["id"], str(exc)[:160]))

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(work, todo))
    ckpt.flush()
    print(f"DONE patched={state['n']} failed={len(state['failed'])} skipped={skipped}")
    for pid, err in state["failed"][:10]:
        print(f"  FAILED {pid}: {err}")
    return len(state["failed"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["plan", "apply", "verify"])
    ap.add_argument("--jobs", default="")
    ap.add_argument("--workers", type=int, default=5)
    args = ap.parse_args()

    if args.cmd == "plan":
        pl = build_plan()
        os.makedirs(os.path.dirname(PLAN_PATH), exist_ok=True)
        with open(PLAN_PATH, "w", encoding="utf-8") as fh:
            json.dump(pl, fh, indent=1, ensure_ascii=False)
        print_plan(pl)
    elif args.cmd == "apply":
        with open(PLAN_PATH, "r", encoding="utf-8") as fh:
            pl = json.load(fh)
        jobs = [j.strip() for j in args.jobs.split(",") if j.strip()] or None
        apply_plan(pl, jobs, args.workers)
    else:
        print("see tools/verify.py")
