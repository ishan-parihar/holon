"""memory.db: institutional memory. The only writer of memory.db.

Scopes, from personal to collective:
  emp:<id>        what one employee has learned (inherited by their successor)
  dept:<slug>     what a department knows
  org             what the whole organization knows
  <project ref>   facts about one project (e.g. traj:<node>)
  class:<name>    lessons about one kind of work, across projects

Items are deduplicated on write: an exact normalized match reinforces the existing item;
a near match (token Jaccard >= 0.85) supersedes it, so memory converges instead of
accreting. Collective intelligence emerges by *promotion*: a lesson that recurs in several
employees' memories is lifted to their department, and one that recurs across several
departments is lifted to the organization.
"""

from __future__ import annotations

import fnmatch
import hashlib
import json
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterable

from holon.core import vocab
from holon.core.db import apply_pragmas, now, write_txn
from holon.core.ids import new_id

KINDS = vocab.MEMORY_KINDS
STEERING_KINDS = vocab.STEERING_KINDS
PERSONAL_KINDS = vocab.PERSONAL_KINDS
NEAR_DUP_JACCARD = 0.85
PROMOTION_JACCARD = 0.6   # lessons phrased differently by different employees still count as the same
# R6: the defaults live here, once. `DEFAULT_CONFIG` in the kernel imports them and
# `Memory.__init__` sets them, so no number is written twice and no `getattr(..., 25)` fallback can
# contradict the config table a reader trusts.
DEFAULT_PROMOTION_THRESHOLD = 2
DEFAULT_REVIEW_DAYS = 0        # 0 = OFF: the machinery ships, the Chair names the window
DEFAULT_STEERING_SLOTS = 25
DEFAULT_NOVELTY_SLOTS = 2
DEFAULT_STEERING_CHARS = 6000  # ~13 live items; 25 of them measured ~11,100 chars of a 24,000-char bundle

# R5/L1: the one list of memory's own log tables. The delete (`prune_logs`), the plan
# (`integrity/gc._memory_log_plan`) and the guard that decides whether to call either all read this,
# so a fourth table is one edit instead of three and the plan cannot drift from the delete.
LOG_WINDOWS: tuple[tuple[str, str, str], ...] = (
    ("episodes", "ts", "episodes_days"),
    ("recall_log", "ts", "recall_log_days"),
    ("context_log", "ts", "context_log_days"),
    # 0007's own table. It was written with a comment promising "the same retention window" and no
    # window existed for it -- a control with a writer and no reader, which is the defect this
    # thread keeps finding. The window is here so the sentence in the migration is true.
    ("usage_log", "ts", "usage_log_days"),
)

# ── hybrid ranking (adopted from memory-wire 0.10, src/recall.rs) ─────────
# Holon ranked a single stream: `bm25(items_fts) LIMIT ?`. memory-wire fuses two — FTS5 BM25 and
# a token-overlap ranker — with Reciprocal Rank Fusion, and ships the constants measured rather
# than chosen: RRF_K 60 and an overlap weight of 0.25 (their `eval/SWEEP_FUSION.md`). Both are
# stdlib arithmetic over two ranked lists, so law 1 is untouched.
#
# What fusion buys here is a *second ordering* over the same pool: bm25 asks "which rows match the
# query terms with the right rarity", overlap asks "which rows contain more of the query's terms",
# and the two disagree exactly where a single long matching document outscores several short
# on-topic ones. What it cannot buy is a wider net — fusion only reorders the bm25 pool, so the
# pool is fetched 5x wider than the caller asked for (min 50) to give the second stream something
# to work with.
RRF_K = 60.0
OVERLAP_WEIGHT = 0.25
CHARS_PER_TOKEN = 4
POOL_MULTIPLIER = 5
POOL_MIN = 50

# M-7: the kinds that go stale. A lesson or a decision is ratified when it is written; a fact about
# the world and an open question are claims that something else can invalidate.
DECAYING_KINDS = ("fact", "open_question")
_WORD = re.compile(r"[a-z0-9]+")


def normalize(text: str) -> str:
    return " ".join(_WORD.findall(text.lower()))


def fp(text: str) -> str:
    return hashlib.sha256(normalize(text).encode()).hexdigest()


def _tokens(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def jaccard(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def fts_query(text: str, max_terms: int = 12) -> str:
    """Turn free text into a safe FTS5 OR-query of distinct words (quoted, no operators)."""
    words, seen = [], set()
    for w in _WORD.findall(text.lower()):
        if len(w) < 3 or w in seen:
            continue
        seen.add(w)
        words.append(f'"{w}"')
        if len(words) >= max_terms:
            break
    return " OR ".join(words)


# ── the write-side scrub (HOLON-MEM v2 G2) ────────────────────────────────────────────────
# Unified on L0 `holon.core.secrets` so memory, incidents, admit, git_sync, janitor, and lint
# share one definition of credential shapes and preserve `[REDACTED:<kind>]` idempotency.
from holon.core.secrets import (  # noqa: E402
    SECRET_PATTERNS as _SECRET_PATTERNS,
    redact_secrets as scrub_text,
    secret_violation,
)

# Q6: what the write door does with a credential shape. "scrub" is the G2 contract — redact,
# never drop. "reject" refuses the write outright and names the indirection to store instead
# (an environment variable's NAME, resolved by `[secrets.dept.<slug>]`), for an instance that
# would rather an agent learn the pointer than have the secret neutralised after the fact.
# The default holds: scrubbing keeps the lesson ("a key was mishandled here") that a rejection
# would lose.
DEFAULT_SECRET_GUARD = "scrub"


# "read prev from the row" -- distinct from an explicit None, which means "nothing preceded this".
_AUTO = object()

# The rationale 0008 wrote on the baseline row it created for every item that predated the trail.
# Spelled here so `revert` can refuse to undo it rather than deleting history.
_BASELINE_RATIONALE = "pre-0008 baseline"


def _matches(globs_json: str, values: list[str]) -> bool:
    """True when an empty glob list means "always", or when any glob matches any value.

    Both sides are matched with `fnmatch`, and a glob is tried against the whole value AND against
    every path segment, because `holon/execution/**` should reach `execution/service.py` as readily as
    it reaches the full relative path -- a matcher that only tried the full string would make the
    natural spelling silently match nothing.
    """
    try:
        globs = json.loads(globs_json or "[]")
    except ValueError:
        return True      # a corrupt row is not a reason to hide a rule from every brief
    if not globs:
        return True
    for v in values:
        if not v:
            continue
        candidates = [v, *v.split("/")]
        for g in globs:
            if any(fnmatch.fnmatch(c, g) or fnmatch.fnmatch(c, g.replace("**", "*")) for c in candidates):
                return True
    return False


_ECHO_MARKERS = (
    "return only result.json",
    "return only json",
    "follow the `holon-employee` skill",
    "do not modify files unless",
)


def is_instruction_echo(text: str) -> bool:
    """True when text looks like echoed prompt/role boilerplate rather than knowledge."""
    norm = " ".join(str(text or "").split()).strip()
    if not norm:
        return True
    low = norm.lower()
    if low.startswith("role:") or low.startswith("you are **"):
        return True
    return any(m in low for m in _ECHO_MARKERS)


class Memory:
    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.fts = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='items_fts'").fetchone() is not None
        # 0007: absent on a database migrated before it, so every reader treats usage as enrichment
        self.usage_log = conn.execute(
            "SELECT 1 FROM sqlite_master WHERE name='usage_log'").fetchone() is not None
        # M-7: how long a decaying kind lives before it is due for review. 0 is OFF, the file's one
        # convention for an unset ceiling: the field is written from here so the demotion pass has
        # something to read, and the number itself is the Chair's (docs/BYLAWS.md §6).
        self.review_window_days = DEFAULT_REVIEW_DAYS
        # M-5: the reachability budget. `live_items` alone renders 25 items by
        # (pinned, uses, recency), and since selection is the only thing that increments `uses`,
        # that ordering is its own reward: measured live on 2026-11-16 the 25th executive steering
        # item had 150 uses, so every item written after it was structurally mute. The portfolio
        # below spends the same 25 slots on four groups, and `novelty_slots` is the exploration
        # term — items that have never been surfaced are guaranteed a look.
        self.steering_slots = DEFAULT_STEERING_SLOTS
        self.novelty_slots = DEFAULT_NOVELTY_SLOTS
        # R1: and the characters those slots may spend. Slots alone measured ~11,100 chars live —
        # 46% of a 24,000-char bundle — which is what starved the plan and the gold standard.
        self.steering_chars = DEFAULT_STEERING_CHARS
        # Q6: "scrub" (default) or "reject" — see `DEFAULT_SECRET_GUARD`. Set by the kernel from
        # `[memory] secret_guard`; a bare `Memory(conn)` keeps the conservative default.
        self.secret_guard = DEFAULT_SECRET_GUARD

    def _review_by(self, kind: str, review_by: str | None) -> str | None:
        """A decaying kind gets a review date unless the caller named one (M-7).

        Measured live 2026-11-16: `review_by` existed on every row and was populated on 0 of 1,706,
        so memory could not represent "expired" and nothing could act on it. Facts and open questions
        go stale; lessons and decisions are ratified and do not.
        """
        if review_by or kind not in DECAYING_KINDS or self.review_window_days <= 0:
            return review_by
        return (datetime.now(timezone.utc) + timedelta(days=self.review_window_days)
                ).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    # ── items ─────────────────────────────────────────────────────────────
    def add_item(self, scope: str, kind: str, content: str, provenance: str, confidence: str = "medium",
                 pinned: bool = False, review_by: str | None = None) -> dict:
        """Returns the live item plus 'action': created | reinforced | superseded."""
        with write_txn(self.conn):
            return self._add_item(scope, kind, content, provenance, confidence, pinned, review_by)

    def add_items(self, entries: list[dict]) -> list[dict]:
        """The same rules as `add_item`, in ONE write transaction (M-3).

        `consolidate` writes up to a dozen items per run and each call took its own `BEGIN IMMEDIATE`
        and ran an FTS near-duplicate search while holding the single write lock. Under N parallel
        consolidations that is the only real contention in the system, and it grows with both N and
        the corpus. One transaction, same per-item result, same dedup.
        """
        out = []
        with write_txn(self.conn):
            for e in entries:
                out.append(self._add_item(e["scope"], e["kind"], e["content"], e.get("provenance") or "",
                                          e.get("confidence", "medium"), e.get("pinned", False),
                                          e.get("review_by")))
        return out

    @staticmethod
    def _sha(text: str) -> str:
        return hashlib.sha256(text.encode()).hexdigest()

    def record_version(self, node_id: str, operation: str, snapshot: dict | None, *,
                       actor: str | None = None, rationale: str | None = None,
                       dream_run_id: str | None = None, prev: str | None = _AUTO) -> str:
        """Append one immutable row to the trail. `snapshot_json` holds the PRIOR content.

        Called by every write that changes an item, inside the caller's transaction, so a version can
        never claim a change that did not happen. `prev_sha256`/`next_sha256` are read from the row
        where it exists, so a caller cannot name a hash the store does not hold.
        """
        if prev is _AUTO:
            row = self.conn.execute("SELECT content_sha256 FROM items WHERE id=?", (node_id,)).fetchone()
            prev = row["content_sha256"] if row else None
        row = self.conn.execute("SELECT content_sha256 FROM items WHERE id=?", (node_id,)).fetchone()
        nxt = row["content_sha256"] if row else None
        vid = new_id("ver")
        self.conn.execute(
            "INSERT INTO memory_versions (version_id, node_id, operation, actor, dream_run_id,"
            " prev_sha256, next_sha256, snapshot_json, rationale, created_at)"
            " VALUES (?,?,?,?,?,?,?,?,?,?)",
            (vid, node_id, operation, actor, dream_run_id, prev, nxt,
             json.dumps(snapshot or {}), rationale, now()))
        return vid

    def history(self, node_id: str) -> list[dict]:
        """Every version of one item, oldest first, with the actor and the reason."""
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM memory_versions WHERE node_id=? ORDER BY created_at, version_id",
            (node_id,))]

    def revert(self, version_id: str) -> dict:
        """Undo the change a version row describes, and record the undo as a new version.

        The undo depends on what the version DID, and that is the whole subtlety:

            create      the item should not exist          -> retire it
            supersede   the prior text should return       -> restore it, clear the pointer
            retire      the retirement was wrong           -> un-retire
            restore     the expiry lift was wrong          -> re-expire

        A pointer-only undo cannot serve the `supersede` case, which is the common one: the text
        changed, and restoring the pointer alone leaves the new text in place. The FTS row follows
        because the `items_fts_*` triggers fire on the UPDATE.
        """
        v = self.conn.execute("SELECT * FROM memory_versions WHERE version_id=?",
                              (version_id,)).fetchone()
        if v is None:
            raise KeyError(f"no memory version {version_id}")
        node = self.conn.execute("SELECT * FROM items WHERE id=?", (v["node_id"],)).fetchone()
        if node is None:
            raise KeyError(f"item {v['node_id']} no longer exists")
        op = v["operation"]
        with write_txn(self.conn):
            if op == "create":
                # 0008 wrote a 'create' row for everything that predated the trail. Undoing THAT
                # would delete history, so it refuses rather than pretending there is a before.
                if (v["rationale"] or "") == _BASELINE_RATIONALE:
                    raise ValueError(
                        f"{version_id} is the pre-0008 baseline: the trail begins there, so there is "
                        f"nothing before it to restore")
                self.conn.execute("UPDATE items SET superseded_by='retired' WHERE id=?", (v["node_id"],))
                self.record_version(v["node_id"], "retire", {"content": node["content"]},
                                    rationale=f"reverts the creation {version_id}")
            elif op == "retire":
                self.conn.execute(
                    "UPDATE items SET superseded_by=NULL WHERE id=? AND superseded_by='retired'",
                    (v["node_id"],))
                self.record_version(v["node_id"], "restore", {"content": node["content"]},
                                    rationale=f"reverts the retirement {version_id}")
            elif op == "restore":
                self.conn.execute(
                    "UPDATE items SET superseded_by=? WHERE id=? AND superseded_by IS NULL",
                    (self.EXPIRED, v["node_id"]))
                self.record_version(v["node_id"], "expire", {"content": node["content"]},
                                    rationale=f"reverts the expiry lift {version_id}")
            else:
                snap = json.loads(v["snapshot_json"])
                content = snap.get("content")
                if content is None:
                    raise ValueError(
                        f"{version_id} carries no prior content, so there is nothing to restore")
                self.conn.execute(
                    "UPDATE items SET content=?, content_sha256=?, superseded_by=NULL WHERE id=?",
                    (content, self._sha(content), v["node_id"]))
                self.record_version(v["node_id"], "revert", {"content": node["content"]},
                                    rationale=f"reverts {version_id}")
        return self.get_item(v["node_id"])

    def _add_item(self, scope: str, kind: str, content: str, provenance: str, confidence: str = "medium",
                  pinned: bool = False, review_by: str | None = None) -> dict:
        """`add_item` without the transaction: the caller holds the write lock."""
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}")
        # BEFORE the strip-check and the fingerprint: a row is redacted once, at the door every
        # writer uses (add_item, add_items and therefore consolidate), and two items differing only
        # in a secret then dedupe to one.
        content = content.strip()
        if self.secret_guard == "reject":
            shape = secret_violation(content)
            if shape:
                raise ValueError(
                    f"refusing to store a plaintext credential ({shape}): memory is readable by "
                    "every brief in scope, so a secret written here is a secret published. Store an "
                    "indirection instead — the environment variable's NAME (never its value), "
                    "resolved by [secrets.dept.<slug>] or the run's environment, e.g. `deploy "
                    "key: $PROD_DEPLOY_KEY`. Set [memory] secret_guard = \"scrub\" to restore "
                    "redaction-on-write.")
        content = scrub_text(content)
        if not content:
            raise ValueError("content is empty")
        f = fp(content)
        same = self.conn.execute(
            "SELECT * FROM items WHERE scope=? AND fingerprint=? AND superseded_by IS NULL", (scope, f)).fetchone()
        if same:
            self.conn.execute("UPDATE items SET uses=uses+1, pinned=max(pinned,?) WHERE id=?",
                              (1 if pinned else 0, same["id"]))
            return {**dict(same), "action": "reinforced"}
        near = self._nearest(scope, kind, content)
        iid = new_id("item")
        self.conn.execute(
            "INSERT INTO items (id, scope, kind, content, provenance, confidence, fingerprint, pinned, valid_from,"
            " review_by, content_sha256) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (iid, scope, kind, content, provenance, confidence, f, 1 if pinned else 0, now(),
             self._review_by(kind, review_by), self._sha(content)))
        self.record_version(iid, "create", None, actor=provenance or None, prev=None)
        action = "created"
        if near is not None:
            self.conn.execute("UPDATE items SET superseded_by=? WHERE id=?", (iid, near["id"]))
            # The version row is written AFTER the pointer moves, so prev_sha256 is the hash of the
            # content being replaced -- which is exactly what a revert needs to restore.
            prior = self.conn.execute("SELECT content FROM items WHERE id=?",
                                      (near["id"],)).fetchone()
            self.record_version(near["id"], "supersede",
                                {"content": prior["content"] if prior else None, "by": iid},
                                rationale=f"superseded by {iid}")
            self.conn.execute("INSERT OR IGNORE INTO links VALUES (?,?,?)", (f"mem:{iid}", f"mem:{near['id']}",
                                                                            "supersedes"))
            if near["pinned"]:
                self.conn.execute("UPDATE items SET pinned=1 WHERE id=?", (iid,))
            action = "superseded"
        return {**self.get_item(iid), "action": action, "superseded": near["id"] if near is not None else None}

    # ── scoped rules (0010) ──────────────────────────────────────────────────────────
    def add_scoped_rule(self, node_id: str, *, stage_globs: list[str] | None = None,
                        path_globs: list[str] | None = None,
                        playbook_globs: list[str] | None = None, priority: int = 0) -> dict:
        """Scope an existing item so it reaches only the briefs it applies to.

        The item stays an ordinary `constraint`/`preference` row: the scope is a property of the rule,
        not a different kind of thing, so `memory show` and the version trail read the same either way.
        """
        item = self.get_item(node_id)
        with write_txn(self.conn):
            self.conn.execute(
                "INSERT OR REPLACE INTO memory_rules_scoped (node_id, stage_globs, path_globs,"
                " playbook_globs, priority, created_at) VALUES (?,?,?,?,?,?)",
                (node_id, json.dumps(stage_globs or []), json.dumps(path_globs or []),
                 json.dumps(playbook_globs or []), priority, now()))
        return {**item, "stage_globs": stage_globs or [], "path_globs": path_globs or [],
                "playbook_globs": playbook_globs or [], "priority": priority}

    def scoped_rules(self) -> list[dict]:
        """Every scoped rule that is still live, with its item."""
        return [dict(r) for r in self.conn.execute(
            "SELECT s.*, i.content, i.kind, i.scope FROM memory_rules_scoped s "
            "JOIN items i ON i.id = s.node_id WHERE i.superseded_by IS NULL "
            "ORDER BY s.priority DESC")]

    def matching_rules(self, stage: str | None = None, paths: list[str] | None = None,
                       playbook: str | None = None) -> list[dict]:
        """The rules whose globs match this brief.

        An empty list means "always" for that axis, so a rule with no globs is a rule for every brief
        -- the same as today's steering, and a deliberate answer rather than an oversight. Globs are
        `fnmatch` patterns matched anywhere in the value, so `*/migrations/*` and `migrations/**`
        both reach a path that contains it; `**` is not special in fnmatch, which is why both spellings
        work rather than only one.
        """
        out = []
        for r in self.scoped_rules():
            if not _matches(r["stage_globs"], [stage] if stage else []):
                continue
            if not _matches(r["path_globs"], paths or []):
                continue
            if not _matches(r["playbook_globs"], [playbook] if playbook else []):
                continue
            out.append(r)
        return out

    def _nearest(self, scope: str, kind: str, content: str) -> sqlite3.Row | None:
        candidates = self.search(content, scopes=[scope], kinds=[kind], limit=8, raw=True)
        best, best_score = None, 0.0
        for c in candidates:
            s = jaccard(c["content"], content)
            if s > best_score:
                best, best_score = c, s
        return best if best_score >= NEAR_DUP_JACCARD else None

    def get_item(self, item_id: str) -> dict:
        r = self.conn.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        if r is None:
            raise LookupError(f"no memory item {item_id}")
        return dict(r)

    def set_pinned(self, item_id: str, pinned: bool) -> dict:
        with write_txn(self.conn):
            self.conn.execute("UPDATE items SET pinned=? WHERE id=?", (1 if pinned else 0, item_id))
        return self.get_item(item_id)

    def retire(self, item_id: str) -> dict:
        """Retire an item, recording what it said so the retirement can be undone (G3)."""
        with write_txn(self.conn):
            row = self.conn.execute("SELECT content FROM items WHERE id=?", (item_id,)).fetchone()
            self.conn.execute("UPDATE items SET superseded_by='retired' WHERE id=? AND superseded_by IS NULL", (item_id,))
            if row is not None and row["content"] is not None:
                self.record_version(item_id, "retire", {"content": row["content"]},
                                    rationale="retired; revert restores the content")
        return self.get_item(item_id)

    def reword(self, item_id: str, content: str, *, actor: str | None = None,
               rationale: str | None = None) -> dict:
        """Rewrite an item's content in place, through the same door a write uses.

        This is the clean path for the two cases the store could not otherwise reach: a
        false-positive wording the audit flags forever, and a stale fact that needs new
        text without a near-duplicate superseding it. The reject guard still refuses a
        credential shape and the scrub still redacts one, so a reword can no more smuggle
        a secret in than `add_item` can. The prior text is snapshotted into the version
        trail, so `memory revert` undoes the reword exactly like any other change.
        """
        content = content.strip()
        if self.secret_guard == "reject":
            shape = secret_violation(content)
            if shape:
                raise ValueError(
                    f"refusing to store a plaintext credential ({shape}): memory is readable "
                    "by every brief in scope, so a secret written here is a secret published. "
                    "Store an indirection instead — the environment variable's NAME (never its "
                    "value), resolved by [secrets.dept.<slug>] or the run's environment. Set "
                    "[memory] secret_guard = \"scrub\" to restore redaction-on-write.")
        content = scrub_text(content)
        if not content:
            raise ValueError("content is empty")
        with write_txn(self.conn):
            prior = self.conn.execute(
                "SELECT content FROM items WHERE id=?", (item_id,)).fetchone()
            if prior is None:
                raise KeyError(f"no memory item {item_id}")
            self.conn.execute(
                "UPDATE items SET content=?, content_sha256=?, fingerprint=? WHERE id=?",
                (content, self._sha(content), fp(content), item_id))
            self.record_version(item_id, "reword", {"content": prior["content"]},
                                actor=actor, rationale=rationale or "content reworded")
        return self.get_item(item_id)

    def retire_artifacts(self, run_id: str) -> int:
        """Retire every artifact pin a run made (a superseded result's pins go with it — the
        organization must not be steered by pointers into work that no longer resolves).
        Returns how many items were retired."""
        with write_txn(self.conn):
            cur = self.conn.execute("UPDATE items SET superseded_by='retired' WHERE kind='artifact' AND "
                                    "superseded_by IS NULL AND provenance LIKE ?", (f"%{run_id}%",))
        return cur.rowcount

    def link(self, from_id: str, to_id: str, rel: str) -> None:
        """A provenance edge between items (supersedes | derived_from | depends_on | contradicts | about)."""
        with write_txn(self.conn):
            self.conn.execute("INSERT OR IGNORE INTO links VALUES (?,?,?)", (from_id, to_id, rel))

    # F4 of docs/design/2026-11-18-the-two-drives-in-tandem.md. The immune system pruned every log
    # table and never touched `items`, so the substrate where outdated VIEWS live had no expiry at
    # all: measured live 2026-11-18, 2,374 live items with 1,795 (76%) never recalled and 43 retired,
    # because `gc` had a window for episodes/recall_log/context_log/usage_log and none for the items
    # themselves. An immune system that cleans the lymph and never the tissue.
    #
    # QUARANTINE, NEVER UNLINK -- the G9 ruling. An expired item is superseded and recoverable, so
    # every autonomous sweep is reversible by construction rather than by promise.
    #
    # Bounded in five directions, because the sweep runs unattended: only decaying kinds (facts and
    # open questions go stale; lessons and decisions are ratified and do not), never pinned, never
    # previously recalled, only past the age window, and `0` means off rather than "everything".
    EXPIRED = "expired"

    def expire_stale(self, days: int = 0, limit: int = 200, dry_run: bool = False) -> list[dict]:
        """Quarantine decaying items that have aged out. Returns what it expired (or would, if dry_run).

        `days` is the age window and `0` disables the sweep entirely -- the same convention every
        other cap in this kernel uses, so an instance that has never named a window keeps everything.
        An item also qualifies when its own `review_by` has passed, because that is the per-item
        judgement made when the item was written, and the sweep should honour it rather than re-decide.
        """
        if days <= 0:
            return []
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        kinds = ",".join("?" * len(DECAYING_KINDS))
        rows = self.conn.execute(
            "SELECT * FROM items WHERE superseded_by IS NULL AND pinned=0 AND uses=0"
            f" AND kind IN ({kinds})"
            " AND (valid_from < ? OR (review_by IS NOT NULL AND review_by < ?))"
            " ORDER BY valid_from ASC LIMIT ?",
            [*DECAYING_KINDS, cutoff, cutoff, limit]).fetchall()
        if dry_run:
            return [dict(r) for r in rows]
        ids = [r["id"] for r in rows]
        if ids:
            with write_txn(self.conn):
                self.conn.execute(
                    "UPDATE items SET superseded_by=? WHERE id IN (%s)" % ",".join("?" * len(ids)),
                    [self.EXPIRED, *ids])
        return [dict(r) for r in rows]

    def restore(self, item_id: str) -> dict:
        """Lift an expiry quarantine (G9: every autonomous act must be reversible).

        Only clears an expiry. A retired or superseded item is not restored by accident: those are
        deliberate human or consolidation decisions, and undoing one is a different act with a
        different owner.
        """
        row = self.conn.execute("SELECT superseded_by FROM items WHERE id=?", (item_id,)).fetchone()
        if row is None:
            raise KeyError(f"no memory item {item_id}")
        if row[0] != self.EXPIRED:
            # REFUSE, rather than update a row that cannot match. The WHERE clause already made this
            # a no-op, but the caller could not tell: `memory restore <retired-item>` printed
            # "restored" and changed nothing. A command that reports success for an act it did not
            # perform is worse than one that refuses -- the operator believes the item is back.
            raise ValueError(
                f"item {item_id} is {row[0] or 'live'}, not expired: only an expiry is lifted. A "
                f"retired or superseded item was a deliberate decision and is undone differently")
        with write_txn(self.conn):
            row = self.conn.execute("SELECT content FROM items WHERE id=?", (item_id,)).fetchone()
            self.conn.execute("UPDATE items SET superseded_by=NULL WHERE id=? AND superseded_by=?",
                              (item_id, self.EXPIRED))
            if row is not None and row["content"] is not None:
                self.record_version(item_id, "restore", {"content": row["content"]},
                                    rationale="an expiry quarantine was lifted")
        return self.get_item(item_id)

    def live_items(self, scopes: Iterable[str], kinds: Iterable[str] | None = None, pinned_only: bool = False,
                   limit: int = 50) -> list[dict]:
        scopes = list(scopes)
        q = "SELECT * FROM items WHERE superseded_by IS NULL AND scope IN (%s)" % ",".join("?" * len(scopes))
        args: list[Any] = scopes
        if kinds:
            kinds = list(kinds)
            q += " AND kind IN (%s)" % ",".join("?" * len(kinds))
            args += kinds
        if pinned_only:
            q += " AND pinned=1"
        q += " ORDER BY pinned DESC, uses DESC, valid_from DESC LIMIT ?"
        return [dict(r) for r in self.conn.execute(q, [*args, limit])]

    def due_for_review(self, limit: int = 50) -> list[dict]:
        """Live decaying items whose `review_by` has passed, oldest first (M-7, R2).

        The writer half of M-7 shipped first and the reader half not at all: `review_by` was
        populated on every decaying item and read by nothing, so memory could represent "expired"
        and no mechanism could act on it. This is the reader. It reports; demotion stays a Chair
        call, because a fact that has aged out is a candidate for retirement rather than a row to
        delete on a timer.
        """
        cutoff = (datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM items WHERE superseded_by IS NULL AND review_by IS NOT NULL"
            " AND review_by < ? ORDER BY review_by ASC LIMIT ?", (cutoff, limit))]

    def never_used(self, scopes: Iterable[str], kinds: Iterable[str] | None = None,
                   limit: int = 10) -> list[dict]:
        """Live items selection has never surfaced, oldest first (M-5's novelty group).

        `uses` is incremented by `mark_used` when an item reaches a brief, so zero means the
        organization has never acted on this memory. An item that was surfaced and ignored is
        evidence; one that was never surfaced is not, and no ranking that reads `uses` will ever
        reach it on its own.
        """
        scopes = list(scopes)
        if not scopes:
            return []
        q = ("SELECT * FROM items WHERE superseded_by IS NULL AND uses=0 AND scope IN (%s)"
             % ",".join("?" * len(scopes)))
        args: list[Any] = list(scopes)
        if kinds:
            kinds = list(kinds)
            q += " AND kind IN (%s)" % ",".join("?" * len(kinds))
            args += kinds
        q += " ORDER BY valid_from ASC LIMIT ?"
        return [dict(r) for r in self.conn.execute(q, [*args, limit])]

    def search(self, text: str, scopes: list[str] | None = None, kinds: list[str] | None = None,
               limit: int = 10, raw: bool = False, fuse: bool = True,
               pool: int | None = None) -> list:
        """Hybrid search: FTS5 bm25 over a widened pool, fused with a token-overlap rank (RRF).

        **`fuse` defaults to True, and that is a measurement -- twice over.** The two streams and
        the RRF constants are adopted from memory-wire 0.10, whose own eval swept them. Holon's
        `eval/recall_eval.py` first swept them here on a PROXY relevance set and fusion came out
        behind (MRR 0.1287 -> 0.1113), so it shipped off. That proxy attributed an item to the run
        that WROTE it; migration 0007 records the run that READ it, and once the eval keyed on that
        -- runs joined to tasks, the same shape as the proxy path -- fusion wins clearly:

            queries: 18   basis: usage_log (the run that read the item)
            bm25    R@1 0.0128  R@5 0.1221  NDCG@10 0.4377  MRR 0.5093
            fused   R@1 0.0286  R@5 0.1402  NDCG@10 0.4796  MRR 0.6917
            delta MRR +0.1824   up 10 / down 2 / tied 6

        A borrowed constant was a hypothesis; a measurement built on the wrong key was worse than
        none, because it looked decisive. Both are recorded in
        docs/design/2026-11-17-memory-wire-comparison.md.

        `fuse=True` only ever *reorders* the bm25 pool — it cannot add a row bm25 never matched, so
        the candidate set is fetched `POOL_MULTIPLIER` wider than `limit` to give the second stream
        something to rank. `pool` overrides that width.

        The pool is wider than `limit` on purpose. Fusion can only reorder what a stream retrieved,
        so a bm25 pool of exactly `limit` rows would make the overlap stream a no-op.
        """
        where, args = ["i.superseded_by IS NULL"], []
        if scopes:
            where.append("i.scope IN (%s)" % ",".join("?" * len(scopes)))
            args += scopes
        if kinds:
            where.append("i.kind IN (%s)" % ",".join("?" * len(kinds)))
            args += kinds
        q = fts_query(text)
        if not q:
            return []
        pool_n = pool or max(limit * POOL_MULTIPLIER, POOL_MIN)
        if self.fts:
            sql = ("SELECT i.* FROM items_fts f JOIN items i ON i.rowid=f.rowid WHERE items_fts MATCH ? AND "
                   + " AND ".join(where) + " ORDER BY bm25(items_fts) LIMIT ?")
            rows = self.conn.execute(sql, [q, *args, pool_n]).fetchall()
        else:
            terms = [t.strip('"') for t in q.split(" OR ")]
            like = " OR ".join("i.content LIKE ?" for _ in terms)
            sql = f"SELECT i.* FROM items i WHERE ({like}) AND " + " AND ".join(where) + " LIMIT ?"
            rows = self.conn.execute(sql, [*(f"%{t}%" for t in terms), *args, pool_n]).fetchall()
        if raw:
            return rows
        items = [dict(r) for r in rows]
        if not fuse or len(items) <= 1:
            return items[:limit]
        by_id = {i["id"]: i for i in items}
        tokens = query_tokens(text)
        scored = [(i, overlap_score(tokens, i["content"])) for i in items]
        overlap_rank = [i["id"] for i, _ in sorted(
            (p for p in scored if p[1] > 0), key=lambda p: (-p[1], p[0]["id"]))]
        fused = rrf_fuse([[i["id"] for i in items], overlap_rank], [1.0, OVERLAP_WEIGHT], limit)
        return [by_id[i] for i, _s in fused if i in by_id]

    def mark_used(self, item_ids: Iterable[str], run_id: str | None = None) -> None:
        """Record that these items reached a brief — how often, and (0007) for whom.

        `uses` alone counts usefulness without attributing it, so the organization can say a memory
        was surfaced 40 times and not say for what. That is why no ranking change could be
        evaluated: building a relevance set meant guessing which read raised the counter, and the
        only available guess (the run that wrote the item, from its `provenance`) names the wrong
        run. `usage_log` is the edge that was missing; `run_id=None` still counts the use and skips
        the row, because a preview that used nothing must not fabricate a reader.
        """
        ids = list(item_ids)
        if not ids:
            return
        with write_txn(self.conn):
            self.conn.execute("UPDATE items SET uses=uses+1 WHERE id IN (%s)" % ",".join("?" * len(ids)), ids)
            if run_id and self.usage_log:
                ts = now()
                self.conn.executemany(
                    "INSERT OR IGNORE INTO usage_log (item_id, run_id, ts) VALUES (?,?,?)",
                    [(i, run_id, ts) for i in ids])

    def usage_edges(self, limit: int = 100_000) -> list[dict]:
        """The item→reader edge 0007 records: `{item_id, run_id, ts}` for every read that named one.

        0007's table is worthless if the only way to read it is to know the schema, so the read
        lives here. `eval/recall_eval.py` is the caller: a relevance set is exactly this edge --
        which run read which item -- and without the capability method the eval had its own SQL and
        the table's shape was declared in two places. Rows with a NULL `run_id` are not written at
        all (a preview is not a read), so every row here is a real one.

        Empty on a database whose migrations predate 0007, which is why every caller must treat it
        as enrichment rather than as a source.
        """
        if not self.usage_log:
            return []
        return [dict(r) for r in self.conn.execute(
            "SELECT item_id, run_id, ts FROM usage_log WHERE run_id IS NOT NULL"
            " ORDER BY ts ASC LIMIT ?", (limit,))]

    # ── episodes + project state ──────────────────────────────────────────
    def add_episode(self, scope: str, digest: str, task_id: str | None = None, run_id: str | None = None,
                    outcome: str | None = None) -> str:
        eid = new_id("episode")
        with write_txn(self.conn):
            self.conn.execute("INSERT INTO episodes (id, scope, task_id, run_id, ts, outcome, digest) VALUES (?,?,?,?,?,?,?)",
                              (eid, scope, task_id, run_id, now(), outcome, digest))
        return eid

    def episodes(self, scope: str | None = None, task_id: str | None = None, limit: int = 10) -> list[dict]:
        q, args = "SELECT * FROM episodes WHERE 1=1", []
        if scope:
            q += " AND scope=?"
            args.append(scope)
        if task_id:
            q += " AND task_id=?"
            args.append(task_id)
        q += " ORDER BY ts DESC LIMIT ?"
        return [dict(r) for r in self.conn.execute(q, [*args, limit])]

    def search_episodes(self, text: str, scopes: list[str] | None = None, limit: int = 5) -> list[dict]:
        q = fts_query(text)
        if not q:
            return []
        scope_sql, args = "", []
        if scopes:
            scope_sql = " AND e.scope IN (%s)" % ",".join("?" * len(scopes))
            args = scopes
        if self.fts:
            rows = self.conn.execute(
                "SELECT e.* FROM episodes_fts f JOIN episodes e ON e.rowid=f.rowid WHERE episodes_fts MATCH ?"
                + scope_sql + " ORDER BY bm25(episodes_fts) LIMIT ?", [q, *args, limit])
        else:
            terms = [t.strip('"') for t in q.split(" OR ")]
            like = " OR ".join("e.digest LIKE ?" for _ in terms)
            rows = self.conn.execute(f"SELECT e.* FROM episodes e WHERE ({like})" + scope_sql + " LIMIT ?",
                                     [*(f"%{t}%" for t in terms), *args, limit])
        return [dict(r) for r in rows]

    def get_state(self, scope: str) -> dict | None:
        r = self.conn.execute("SELECT * FROM project_state WHERE scope=?", (scope,)).fetchone()
        return dict(r) if r else None

    def update_state(self, scope: str, run_id: str | None = None, **fields: str | None) -> dict:
        allowed = {"summary", "current_focus", "next_steps", "open_questions"}
        fields = {k: v for k, v in fields.items() if k in allowed and v is not None}
        with write_txn(self.conn):
            self.conn.execute("INSERT OR IGNORE INTO project_state (scope, updated_at) VALUES (?,?)", (scope, now()))
            for k, v in fields.items():
                self.conn.execute(f"UPDATE project_state SET {k}=? WHERE scope=?", (v, scope))
            self.conn.execute("UPDATE project_state SET updated_at=?, updated_by_run=coalesce(?, updated_by_run)"
                              " WHERE scope=?", (now(), run_id, scope))
        return self.get_state(scope)

    def log_context(self, run_id: str, chars: int, budget: int, sections: list[str], degraded: list[str]) -> None:
        with write_txn(self.conn):
            self.conn.execute("INSERT OR REPLACE INTO context_log VALUES (?,?,?,?,?,?)",
                              (run_id, now(), chars, budget, json.dumps(sections),
                               json.dumps(degraded) if degraded else None))

    def log_recall(self, question: str, items: int = 0, episodes: int = 0, skills: int = 0,
                   playbooks: int = 0, gold: int = 0) -> None:
        """R-2's sensor: every recall records what it found, so cross-domain recall misses become
        measurable — a stretch of zero-hit recalls is the trigger to revisit ranking."""
        with write_txn(self.conn):
            self.conn.execute("INSERT OR REPLACE INTO recall_log VALUES (?,?,?,?,?,?,?,?)",
                              (new_id("recall"), now(), question, items, episodes, skills, playbooks, gold))

    # ── retention (M-4) ───────────────────────────────────────────────────
    def prune_logs(self, retention: dict) -> dict:
        """Collect this database's own logs past their `[retention]` windows.

        `holon gc` collected run directories, messages and dispatches and knew nothing about the
        three tables that grow on every run: `episodes` (the "earlier runs of this work" section),
        `recall_log` (the M-2 sensor) and `context_log`. At the measured rate that is ~1,500
        episodes and ~600 context rows a month, forever. The windows default to 0 = keep, the
        file's one convention: the Chair names a window, the kernel does not invent one.

        The delete lives here rather than in `integrity/gc.py` because this module is the only
        writer of memory.db (law 3). `gc` plans it read-only and calls this.
        """
        out: dict = {}
        for table, column, key in LOG_WINDOWS:
            days = int(retention.get(key, 0) or 0)
            out[table] = {"days": days, "rows": 0}
            if days <= 0:
                continue
            cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
            with write_txn(self.conn):
                cur = self.conn.execute(f"DELETE FROM {table} WHERE {column} < ?", (cutoff,))
                out[table]["rows"] = cur.rowcount
        return out

    # ── consolidation (the write path after every run) ────────────────────
    def consolidate(self, task: dict, run_id: str, env: dict, employee_id: str | None = None,
                    dept_scope: str | None = None, stage: str = "execute") -> dict:
        """Deterministic consolidation of any stage's result into memory. Lessons become the employee's
        own; facts, decisions and constraints belong to the project (or department); research terrain
        becomes sourced facts. Nothing here needs an LLM."""
        work_scope = task.get("project_ref") or dept_scope or "org"
        personal = f"emp:{employee_id}" if employee_id else work_scope
        prov = f"work:{run_id}"
        # M-3: one write transaction for the whole run's memory, not one per item. The rules are
        # unchanged and so is the per-item `action`; only the number of times the single write lock
        # is taken changes, which is what parallel agents were queuing behind.
        entries: list[dict] = []

        def _add(scope: str, kind: str, content: str, provenance: str, confidence: str = "medium") -> int:
            entries.append({"scope": scope, "kind": kind, "content": content,
                            "provenance": provenance, "confidence": confidence})
            return len(entries) - 1

        lesson_slots: list[tuple[int, str]] = []
        if not env.get("_admission_blocked") and env.get("outcome") != "failure":
            for t in env.get("terrain") or []:
                if not is_instruction_echo(t.get("content", "")):
                    _add(work_scope, t.get("kind", "fact"), t["content"],
                         f"terrain:{task['id']} {t.get('source', '')}".strip(),
                         t.get("confidence", "medium"))
            for q in env.get("open_questions") or []:
                if not is_instruction_echo(q):
                    _add(work_scope, "open_question", q, prov)
            for group, default_kind in ((env.get("learnings") or [], "lesson"),
                                        (env.get("decisions") or [], "decision")):
                for e in group:
                    if isinstance(e, str):
                        e = {"content": e}
                    if is_instruction_echo(e.get("content", "")):
                        continue
                    kind = e.get("kind", default_kind)
                    scope = personal if kind in PERSONAL_KINDS else work_scope
                    lesson_slots.append((_add(scope, kind, e["content"], prov,
                                              e.get("confidence", "medium")), kind))
        for b in env.get("blockers") or []:
            text = b if isinstance(b, str) else json.dumps(b)
            _add(work_scope, "open_question", f"Blocker on '{task['title']}': {text}", prov)

        items = self.add_items(entries) if entries else []
        written = [{"id": it["id"], "scope": it["scope"], "action": it["action"]} for it in items]
        lessons = [items[i] for i, kind in lesson_slots if kind == "lesson"]
        # Artifacts are pinned by the service at submit (`Kernel._pin_artifacts`, A2) — one writer,
        # at the seam where the run is known; consolidate must not double-pin (the fingerprint
        # rule would only mask the redundancy by reinforcing).
        if stage != "execute":
            return {"scope": work_scope, "personal_scope": personal, "items": written, "lessons": lessons,
                    "episode": None, "state": None}
        digest = f"[{env['outcome']}] {task['title']}: {env['summary']}"
        if env.get("next_intent"):
            digest += f"\nNext: {env['next_intent']}"
        eid = self.add_episode(work_scope, digest, task["id"], run_id, env["outcome"])
        state = self.update_state(work_scope, run_id, current_focus=task["title"], next_steps=env.get("next_intent"))
        return {"scope": work_scope, "personal_scope": personal, "items": written, "lessons": lessons,
                "episode": eid, "state": state}

    def promote_recurring(self, item: dict, sibling_scopes: list[str], target_scope: str,
                          threshold: int = 2) -> dict | None:
        """Lift a lesson to a wider scope when it recurs independently in `threshold` or more
        sibling scopes (employees of a department, or departments of the organization)."""
        if item["scope"] not in sibling_scopes:
            return None
        matches = [r for r in self.search(item["content"], scopes=sibling_scopes, kinds=[item["kind"]], limit=50)
                   if jaccard(r["content"], item["content"]) >= PROMOTION_JACCARD]
        scopes = {r["scope"] for r in matches} | {item["scope"]}
        if len(scopes) < threshold:
            return None
        sources = sorted({item["id"], *(r["id"] for r in matches)})
        promoted = self.add_item(target_scope, item["kind"], item["content"],
                                 "promoted:" + ",".join(sources[:8]), confidence="high")
        if promoted["action"] == "created":
            with write_txn(self.conn):
                for sid in sources:
                    self.conn.execute("INSERT OR IGNORE INTO links VALUES (?,?,?)",
                                      (f"mem:{promoted['id']}", f"mem:{sid}", "derived_from"))
        return {**promoted, "from_scopes": sorted(scopes)}

    def record_review(self, task: dict, author: str | None, decision: str, note: str | None,
                      dept_scope: str | None = None) -> list[dict]:
        """Plan-review notes are the richest learning signal: store them where future planners
        will read them: the project (or department), the task class, and the author's own memory."""
        if not note or not note.strip():
            return []
        content = f"Plan review ({decision}) of '{task['title']}': {note.strip()}"
        out = [self.add_item(task.get("project_ref") or dept_scope or "org", "preference", content, "chair",
                             confidence="high")]
        if task.get("task_class"):
            out.append(self.add_item(f"class:{task['task_class']}", "preference", note.strip(), "chair",
                                     confidence="high"))
        if author:
            out.append(self.add_item(f"emp:{author}", "lesson", content, "chair", confidence="high"))
        return out


def query_tokens(text: str) -> list[str]:
    """Lowercased word tokens of length > 1 — the unit both the overlap rank and the trim count."""
    return [t for t in re.split(r"[^\w]+", (text or "").lower()) if len(t) > 1]


def overlap_score(tokens: list[str], content: str) -> int:
    """How many distinct query tokens appear in `content` (memory-wire `overlap_score`).

    A presence test, not a term-frequency one: it counts a query token once however often it
    recurs, which is what makes it an *independent* signal from bm25 rather than a second copy of
    it. Distinct because a token seen twice must not outweigh two different tokens seen once.
    """
    if not tokens or not content:
        return 0
    return len(set(tokens) & set(query_tokens(content)))


def rrf_fuse(streams: list[list[str]], weights: list[float], limit: int) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion: score = Σ wᵢ / (k + rankᵢ), best first (memory-wire `rrf_fuse`).

    A zero weight means the stream is not a stream: it contributes neither a score nor an entry, so
    a one-stream call returns exactly that stream's order. That is what makes `bm25`-only a special
    case of the same function rather than a separate path to keep in step.
    """
    k = max(RRF_K, 1.0)
    scores: dict[str, float] = {}
    for stream, weight in zip(streams, weights):
        if not weight:
            continue
        for rank, key in enumerate(stream, 1):
            scores[key] = scores.get(key, 0.0) + weight / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]


def trim_to_budget(items: list[dict], budget: int, marker: str = "\n…[truncated]",
                   measure=None) -> list[dict]:
    """Cut item content so the rendered list fits `budget`, truncating rather than dropping.

    memory-wire's rule (`TRUNCATION_MARKER`, and its recall docs: "token-budget trim (truncate,
    never drop)"). Dropping the tail would silently answer a narrower question than the caller
    asked; truncating keeps every candidate visible and says where it was cut. `budget` is in
    characters, `CHARS_PER_TOKEN` above records the ~4 chars/token the figure was sized against.

    `measure(item) -> int` is what one item costs the caller, because the content is not what a
    renderer emits: a brief adds provenance, kind and a bullet around it. The caller passes its own
    formatter so the budget is spent on the bytes it will actually produce, rather than on a second
    approximation of them that drifts from the first.
    """
    if budget <= 0:
        return items
    measure = measure or (lambda it: len(it.get("content") or ""))
    out, spent = [], 0
    for it in items:
        cost = measure(it)
        remaining = budget - spent
        if remaining <= 0:
            break
        if cost <= remaining:
            out.append(it)
            spent += cost
            continue
        content = it.get("content") or ""
        # if the marker alone does not fit, emitting a stub would overspend the allowance it was
        # given -- stop instead, so the caller can always rely on `sum(measure(i)) <= budget`
        if remaining <= measure({**it, "content": marker}):
            break
        head = remaining - measure({**it, "content": marker})
        out.append({**it, "content": content[:head] + marker})
        spent = budget
    return out


def scope_for(task: dict, dept_scope: str | None = None) -> str:
    return task.get("project_ref") or dept_scope or "org"


# ── canonical v2 migration (Wave-3 C.1 / C-09) ────────────────────────────
#
# The live estate's memory.db still sits at the pre-v2 path
# (`capabilities/memory/memory.db`, ~173 MB) while `var/db/memory/` is empty.
# `Home.memory_db` already prefers the v2 shard once it exists — this is the
# tool that puts it there: an online `.backup()` snapshot, verified table-by-
# table, with the legacy file LEFT IN PLACE as the quarantine copy until the
# Chair explicitly retires it.
#
#   * idempotent: an existing target is verified against the source, never
#     overwritten and never re-copied
#   * reversible: the source is never touched, so undo is deleting the shard
#   * dry-run by default; `apply=True` is the only write path

LEGACY_MEMORY_REL = Path("capabilities") / "memory" / "memory.db"
V2_MEMORY_REL = Path("var") / "db" / "memory" / "memory.db"

# The built-in retention floor for memory's append-only telemetry logs (C-09).
# 173 MB of live memory.db is ~190k log rows and counting; `items`, `episodes`
# and `links` are never touched by this window — only `usage_log`, `recall_log`
# and `context_log` prune. `gc` treats these as the *default* for the three
# named log windows; an operator who writes `[memory] log_retention_d` in
# holon.toml (even 0) owns the windows itself and the built-in stays out.
BUILTIN_LOG_RETENTION_D = 60
BUILTIN_LOG_TABLES = frozenset({"usage_log", "recall_log", "context_log"})


def _home_root(home) -> Path:
    # NB: `Path.root` is the filesystem anchor ('/'), NOT a home root — a Path
    # must be returned as itself before any attribute probing.
    if isinstance(home, Path):
        return home
    if isinstance(home, str):
        return Path(home).expanduser()
    return Path(home.root).expanduser()


def legacy_memory_path(home) -> Path:
    return _home_root(home) / LEGACY_MEMORY_REL


def v2_memory_path(home) -> Path:
    return _home_root(home) / V2_MEMORY_REL


def memory_table_names(conn: sqlite3.Connection) -> list[str]:
    """Every user table in memory.db, FTS5 shadow tables included — the
    verification compares the full inventory so nothing can drift silently."""
    return [r[0] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND name NOT LIKE 'sqlite_%' ORDER BY name")]


def memory_table_counts(conn: sqlite3.Connection) -> dict[str, int]:
    out: dict[str, int] = {}
    for table in memory_table_names(conn):
        out[table] = conn.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
    return out


def _open_ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=30.0)


def _integrity_ok(conn: sqlite3.Connection) -> bool:
    try:
        rows = conn.execute("PRAGMA integrity_check").fetchall()
    except sqlite3.Error:
        return False
    return len(rows) == 1 and rows[0][0] == "ok"


def _fts_probe(conn: sqlite3.Connection) -> dict:
    """Sanity that the FTS indexes answer a real MATCH and mirror their base
    tables 1:1. Returns flags; `match_error` set means the index is suspect."""
    out: dict[str, Any] = {"items_fts": False, "episodes_fts": False,
                           "match_rows": None, "counts_match": None}
    tables = set(memory_table_names(conn))
    if "items_fts" in tables:
        out["items_fts"] = True
        try:
            row = conn.execute(
                "SELECT content FROM items WHERE superseded_by IS NULL LIMIT 1").fetchone()
            q = fts_query(row[0] if row else "memory") or '"memory"'
            out["match_rows"] = conn.execute(
                "SELECT count(*) FROM items_fts WHERE items_fts MATCH ?",
                (q,)).fetchone()[0]
        except sqlite3.Error as e:
            out["match_error"] = str(e)
        try:
            out["counts_match"] = (
                conn.execute("SELECT count(*) FROM items_fts").fetchone()[0]
                == conn.execute("SELECT count(*) FROM items").fetchone()[0])
        except sqlite3.Error:
            out["counts_match"] = None
    if "episodes_fts" in tables:
        out["episodes_fts"] = True
    return out


def _verify_snapshot(path: Path, expected: dict[str, int]) -> dict:
    conn = _open_ro(path)
    try:
        counts = memory_table_counts(conn)
        fts = _fts_probe(conn)
        return {
            "integrity_ok": _integrity_ok(conn),
            "counts_match": counts == expected,
            "table_counts": counts,
            "fts": fts,
            "verified": (_integrity_ok(conn) and counts == expected
                         and not fts.get("match_error")),
        }
    finally:
        conn.close()


def migration_status(home) -> dict:
    """Read-only: where the memory store lives and whether the v2 shard exists."""
    root = _home_root(home)
    src, dst = legacy_memory_path(root), v2_memory_path(root)
    return {
        "layout": "multi_repo" if (root / "holding" / "holding.toml").is_file()
                  or (root / "ventures").is_dir() else "legacy_single",
        "legacy_path": str(src),
        "legacy_exists": src.is_file(),
        "legacy_bytes": src.stat().st_size if src.is_file() else 0,
        "v2_path": str(dst),
        "v2_exists": dst.is_file(),
        "v2_bytes": dst.stat().st_size if dst.is_file() else 0,
        "active_path": str(getattr(home, "memory_db", dst)),
    }


def migrate_to_v2(home, *, apply: bool = False) -> dict:
    """Plan (or perform) the canonical move of memory.db to `var/db/memory/`.

    Dry-run (`apply=False`, the default) opens the legacy file read-only and
    reports integrity, per-table row counts and the FTS probe — zero writes.
    `apply=True` runs SQLite's online `.backup()` into the v2 path, checkpoints
    the WAL, then re-opens the shard read-only and verifies integrity, exact
    row counts across every table and an FTS MATCH sanity query before
    reporting `verified`. The legacy file is never modified or deleted.
    """
    root = _home_root(home)
    src, dst = legacy_memory_path(root), v2_memory_path(root)
    report: dict[str, Any] = {
        "source": str(src), "target": str(dst), "apply": bool(apply),
        "status": None,
    }
    if not src.is_file():
        report.update(status="nothing_to_migrate",
                      reason="no legacy capabilities/memory/memory.db")
        return report
    report["source_bytes"] = src.stat().st_size

    if dst.exists():
        # Idempotent re-run: verify the existing shard against the legacy
        # source. Never overwrite, never re-copy — a mismatch is reported,
        # not repaired silently.
        sconn = _open_ro(src)
        try:
            expected = memory_table_counts(sconn)
        finally:
            sconn.close()
        ver = _verify_snapshot(dst, expected)
        report.update(status="already_present", target_bytes=dst.stat().st_size,
                      verified=ver["verified"], verification=ver)
        return report

    sconn = _open_ro(src)
    try:
        expected = memory_table_counts(sconn)
        report["source_integrity_ok"] = _integrity_ok(sconn)
        report["source_tables"] = expected
        report["source_total_rows"] = sum(expected.values())
        report["source_fts"] = _fts_probe(sconn)
    finally:
        sconn.close()

    if not apply:
        report["status"] = "dry_run"
        report["legacy_retained"] = True
        return report

    dst.parent.mkdir(parents=True, exist_ok=True)
    sconn = _open_ro(src)
    try:
        dconn = sqlite3.connect(dst, timeout=30.0)
        try:
            apply_pragmas(dconn)
            sconn.backup(dconn)
            dconn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            dconn.close()
    finally:
        sconn.close()
    for suffix in ("-wal", "-shm", "-journal"):
        side = Path(str(dst) + suffix)
        if side.exists():
            side.unlink()

    ver = _verify_snapshot(dst, expected)
    report.update(
        status="migrated" if ver["verified"] else "migrated_unverified",
        target_bytes=dst.stat().st_size,
        verified=ver["verified"], verification=ver,
        legacy_retained=True,
        note="legacy capabilities/memory/memory.db left in place as the "
             "quarantine copy; Home.memory_db now prefers the v2 shard",
    )
    return report
