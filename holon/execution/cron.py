"""Minimal 5-field cron (minute hour day-of-month month day-of-week), UTC.

Supports *, lists (a,b), ranges (a-b), steps (*/n, a-b/n). Day-of-month and day-of-week
follow the classic rule: if both are restricted, either may match.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

_RANGES = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]  # day-of-week 7 = Sunday, as 0


# The ceiling on `count_after`: a safety valve, not a policy. It is a MODULE constant with no
# operator control on purpose — it exists only so a pathological expression over a multi-year gap
# stops rather than spinning, and every value of it that is reachable in practice is zero.
COUNT_CAP = 100_000


class CronError(ValueError):
    pass


def parse_iso(s: str) -> datetime:
    """Parse an ISO-8601 timestamp string into a UTC-aware datetime (tolerant of `Z` and naive stamps)."""
    t = str(s).strip()
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    dt = datetime.fromisoformat(t)
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _field(spec: str, lo: int, hi: int) -> set[int]:
    out: set[int] = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/", 1)
            step = int(s)
            if step < 1:
                raise CronError(f"bad step in '{spec}'")
        if part == "*":
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
        else:
            a = b = int(part)
        if a < lo or b > hi or a > b:
            raise CronError(f"'{spec}' out of range {lo}-{hi}")
        out.update(range(a, b + 1, step))
    return out


class Cron:
    def __init__(self, expr: str):
        parts = expr.split()
        if len(parts) != 5:
            raise CronError(f"cron needs 5 fields, got {len(parts)}: '{expr}'")
        try:
            self.sets = [_field(p, lo, hi) for p, (lo, hi) in zip(parts, _RANGES, strict=True)]
        except ValueError as e:
            raise CronError(str(e)) from None
        self.sets[4] = {0 if d == 7 else d for d in self.sets[4]}
        self.dom_any = parts[2] == "*"
        self.dow_any = parts[4] == "*"
        self.expr = expr

    def _day_ok(self, dt: datetime) -> bool:
        dom = dt.day in self.sets[2]
        dow = (dt.isoweekday() % 7) in self.sets[4]
        if self.dom_any and self.dow_any:
            return True
        if self.dom_any:
            return dow
        if self.dow_any:
            return dom
        return dom or dow

    def next_after(self, dt: datetime) -> datetime:
        t = dt.astimezone(timezone.utc).replace(second=0, microsecond=0) + timedelta(minutes=1)
        limit = t + timedelta(days=366 * 5)
        while t < limit:
            if t.month not in self.sets[3] or not self._day_ok(t):
                t = (t + timedelta(days=1)).replace(hour=0, minute=0)
                continue
            if t.hour not in self.sets[1]:
                t = (t + timedelta(hours=1)).replace(minute=0)
                continue
            if t.minute not in self.sets[0]:
                t += timedelta(minutes=1)
                continue
            return t
        raise CronError(f"'{self.expr}' never fires")

    def period_after(self, dt: datetime) -> timedelta:
        """The gap between this clock's next two fires, measured from `dt`.

        A schedule's own cadence, which is what a staleness check has to compare against: a
        fixed grace period cannot serve both a `*/5` job (five minutes late is a dead clock) and
        a weekly one (five minutes late is nothing). Measured from two consecutive fires rather
        than from `dt` to the next one, because the latter is not the period — asking a daily
        clock at 09:00 for its next fire gives 22 hours, not 24.

        Raises `CronError` when the clock does not fire within the search limit (a `0 0 30 2 *`
        expression), which the caller reads as "no period to compare against" rather than as a
        zero that would make every row look stalled.
        """
        first = self.next_after(dt)
        return self.next_after(first) - first

    def count_after(self, start: datetime, until: datetime) -> int:
        """How many times this clock fires in `(start, until]`.

        `take_due` advances a schedule to its next fire computed from `now`, so a clock that
        was down across several windows fires ONCE and jumps forward — the windows in between
        are skipped, and until this existed nothing counted them. A daily schedule behind a
        three-day outage looked identical to one that ran every day: `last_run_at` was `now`
        either way.

        Counted by walking `next_after`, which skips whole days and hours rather than minutes,
        so an on-time firing costs one step. The cap is a guard, not a semantic: a cron whose
        gaps are longer than the span returns 0 without walking, and a pathological expr that
        matches every minute of a multi-year gap stops at `COUNT_CAP` rather than spinning.
        """
        cap = COUNT_CAP
        n, t, cursor = 0, None, start
        while n < cap:
            try:
                t = self.next_after(cursor)
            except CronError:
                return n
            if t > until:
                return n
            n += 1
            cursor = t
        return n
