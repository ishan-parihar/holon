"""`holon/ux/`: the shared user-experience projection & command façade.

One read/command layer every operator surface draws from — the Web Command
Center, the Telegram dashboard and conversational bot, and the push briefing —
instead of four divergent reads of the same tables (`docs/audits/
user-ux-wave-1-report.md`). The projections here are pure reads over `work.db`
through the Kernel's own connections; the commands route Chair acts through the
same audited `Work`/`Org`/`Schedules` methods the CLI verbs call, so an act taken
from any surface lands in the hash-chained event log identically.

Stdlib only (law 1); no harness is named here (law 2) — surfaces live in
`adapters/` and consume these views.
"""

from __future__ import annotations

from holon.ux import act, views

__all__ = ["act", "views",
           "pulse", "inbox", "dept_scorecard", "evolution", "trace"]

pulse = views.pulse
inbox = views.inbox
dept_scorecard = views.dept_scorecard
evolution = views.evolution
trace = views.trace
