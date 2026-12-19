"""Systemd unit cohorts owned by the supervisor/watchdog lifecycle (leaf constants).

Kept separate from `holon.execution.supervisor` so `holon.integrity.doctor` can read them
without forming a cycle through `supervisor -> service -> kernel_housekeeping -> doctor`.
"""

LEGACY_UNITS = ("holon-tick.service", "holon-tick.timer", "holon-broker.service")
WATCHDOG_UNITS = ("holon-watchdog.service", "holon-watchdog.timer")
