"""Cumulative token and USD budget admission (`reserve -> adopt -> reconcile`).

Unknown liability is never treated as zero:
- An unsettled (`pending_reconciliation`) reservation whose cap cannot absorb
  more spend raises `BudgetUnsettled` (retryable once the in-flight run settles).
- A settled unknown or an exhausted cap raises `BudgetAdmissionError`.
"""

from __future__ import annotations

import contextlib
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterable

from holon.core import db


class BudgetAdmissionError(ValueError):
    """A configured cap is exhausted or its liability is permanently indeterminate."""


class BudgetUnsettled(BudgetAdmissionError):
    """Indeterminate only because an earlier in-flight run has not settled yet."""


@dataclass(frozen=True)
class BudgetPolicy:
    max_usd: float | None = None
    max_tokens: int | None = None
    max_attempts: int | None = None

    def __post_init__(self) -> None:
        if self.max_usd is not None and (not math.isfinite(self.max_usd) or self.max_usd < 0):
            raise ValueError("max_usd must be finite and nonnegative")
        if self.max_tokens is not None and (isinstance(self.max_tokens, bool) or self.max_tokens < 0):
            raise ValueError("max_tokens must be a nonnegative integer")
        if self.max_attempts is not None and (isinstance(self.max_attempts, bool) or self.max_attempts < 0):
            raise ValueError("max_attempts must be a nonnegative integer")


@dataclass(frozen=True)
class BudgetLiability:
    tokens: int | None = None
    usd: float | None = None
    cost_state: str = "known"  # known | unknown

    def __post_init__(self) -> None:
        if self.cost_state not in ("known", "unknown"):
            raise ValueError(f"invalid cost_state: {self.cost_state!r}")
        if self.tokens is not None and (isinstance(self.tokens, bool) or self.tokens < 0):
            raise ValueError("tokens must be nonnegative")
        if self.usd is not None and (not math.isfinite(self.usd) or self.usd < 0):
            raise ValueError("usd must be finite and nonnegative")


def _totals(records: Iterable[dict]) -> dict:
    recs = [r for r in records if r["state"] != "released"]
    out: dict = {"attempts": len(recs)}
    for field in ("tokens", "usd"):
        values: list[float | int | None] = []
        complete = True
        for r in recs:
            pending = r["state"] == "pending_reconciliation"
            val = r[field]
            if val is None or pending or r.get("cost_state") == "unknown":
                complete = False
            values.append(val)
        known = [v for v in values if v is not None]
        if field == "usd":
            subtotal: float | int = float(sum((Decimal(str(v)) for v in known), Decimal(0)))
        else:
            subtotal = int(sum(known))
        out[field] = {
            "total": subtotal if complete else None,
            "known_subtotal": subtotal,
            "state": "known" if complete else ("partial" if known else "unknown"),
        }
    return out


def check_admission(policy: BudgetPolicy | None, records: Iterable[dict],
                    incoming: BudgetLiability | None = None) -> None:
    if policy is None:
        return
    recs = list(records)
    if incoming is not None:
        recs.append({
            "state": "settled",
            "tokens": incoming.tokens,
            "usd": incoming.usd,
            "cost_state": incoming.cost_state,
        })
    t = _totals(recs)
    for cap, metric in (("max_usd", "usd"), ("max_tokens", "tokens"), ("max_attempts", "attempts")):
        limit = getattr(policy, cap)
        if limit is None:
            continue
        val = t[metric] if metric == "attempts" else t[metric]["total"]
        if val is None:
            settled = [r for r in recs if r["state"] != "pending_reconciliation"]
            settled_val = _totals(settled)[metric]["total"]
            if settled_val is not None:
                if settled_val > limit:
                    raise BudgetAdmissionError(
                        f"{cap}: exhausted: settled spend {settled_val:g} exceeds cap {limit:g}")
                raise BudgetUnsettled(
                    f"{cap}: indeterminate: an earlier run has not reconciled {metric} yet")
            raise BudgetAdmissionError(
                f"{cap}: indeterminate: a settled attempt has unknown {metric}")
        if val > limit:
            raise BudgetAdmissionError(
                f"{cap}: exhausted: projected total {val:g} exceeds cap {limit:g}")


class BudgetLedger:
    """SQLite WAL reservation and reconciliation ledger under `$HOLON_HOME/execution/runtime/`."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path).expanduser().resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._tx() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS budget_entries (
                    run_id TEXT PRIMARY KEY,
                    scope TEXT NOT NULL,
                    state TEXT NOT NULL,
                    allowance_tokens INTEGER,
                    allowance_usd REAL,
                    actual_tokens INTEGER,
                    actual_usd REAL,
                    cost_state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.execute("CREATE INDEX IF NOT EXISTS idx_budget_scope_ts ON budget_entries(scope, created_at)")
            db.ensure_schema_version(conn, "aux:budgets", 1)

    @contextlib.contextmanager
    def _tx(self):
        # ONE CONNECTION CONTRACT FOR EVERY RUNTIME STORE. This opened its own
        # `sqlite3.connect` with a 2 s busy timeout and no WAL, so a concurrent
        # worker hit `database is locked` while every other store waited 15 s.
        conn = db.connect(self.db_path)
        try:
            with db.write_txn(conn):
                yield conn
        finally:
            db.close(conn)

    @staticmethod
    def _now_iso() -> str:
        return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")

    def reserve(self, scope: str, run_id: str, allowance: BudgetLiability | None = None,
                *, tokens: int | None = None, usd: float | None = None) -> None:
        if allowance is None:
            allowance = BudgetLiability(tokens=tokens, usd=usd, cost_state="known")
        ts = self._now_iso()
        with self._tx() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO budget_entries "
                "(run_id, scope, state, allowance_tokens, allowance_usd, actual_tokens, actual_usd, "
                "cost_state, created_at, updated_at) VALUES (?, ?, 'pending_reconciliation', ?, ?, NULL, NULL, ?, ?, ?)",
                (run_id, scope, allowance.tokens, allowance.usd, allowance.cost_state, ts, ts),
            )

    def reconcile(self, run_id: str, actual: BudgetLiability | None = None,
                  *, tokens_in: int | None = None, tokens_out: int | None = None,
                  cost: float | None = None) -> None:
        if actual is None:
            tot_tokens = ((tokens_in or 0) + (tokens_out or 0)) if (tokens_in is not None or tokens_out is not None) else None
            actual = BudgetLiability(
                tokens=tot_tokens,
                usd=float(cost) if cost is not None else None,
                cost_state="known" if (tot_tokens is not None or cost is not None) else "unknown",
            )
        ts = self._now_iso()
        with self._tx() as conn:
            conn.execute(
                "UPDATE budget_entries SET state='settled', actual_tokens=?, actual_usd=?, "
                "cost_state=?, updated_at=? WHERE run_id=?",
                (actual.tokens, actual.usd, actual.cost_state, ts, run_id),
            )

    def release(self, run_id: str) -> None:
        ts = self._now_iso()
        with self._tx() as conn:
            conn.execute("UPDATE budget_entries SET state='released', updated_at=? WHERE run_id=?",
                         (ts, run_id))

    def records(self, scope: str, *, since_hours: float | None = 24.0) -> list[dict]:
        since = None
        if since_hours is not None:
            since = (datetime.now(timezone.utc) - timedelta(hours=since_hours)).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        with self._tx() as conn:
            if since is not None:
                rows = conn.execute(
                    "SELECT * FROM budget_entries WHERE scope=? AND created_at>? ORDER BY created_at",
                    (scope, since),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM budget_entries WHERE scope=? ORDER BY created_at", (scope,),
                ).fetchall()
        out = []
        for r in rows:
            settled = r["state"] == "settled"
            out.append({
                "run_id": r["run_id"],
                "state": r["state"],
                "tokens": r["actual_tokens"] if settled else r["allowance_tokens"],
                "usd": r["actual_usd"] if settled else r["allowance_usd"],
                "cost_state": r["cost_state"],
            })
        return out

    def check_admission(self, scope: str, policy: BudgetPolicy,
                        incoming: BudgetLiability | None = None,
                        *, since_hours: float | None = 24.0) -> None:
        check_admission(policy, self.records(scope, since_hours=since_hours), incoming=incoming)

    def pending_run_ids(self) -> list[str]:
        """Reservations still in flight: the reconciliation sweep's work list."""
        with self._tx() as conn:
            return [r[0] for r in conn.execute(
                "SELECT run_id FROM budget_entries WHERE state='pending_reconciliation'")]

    def summary(self, scope: str, *, since_hours: float | None = 24.0) -> dict:
        return _totals(self.records(scope, since_hours=since_hours))
