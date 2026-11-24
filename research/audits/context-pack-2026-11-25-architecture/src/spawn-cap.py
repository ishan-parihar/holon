--- lines 4540-4580 ---
                # row aborted `tick()` for EVERY later schedule, and `take_due` had already
                # advanced their `next_run_at` in its own transaction, so those windows were gone
                # with no row saying so. Measured while red-teaming this design: the wake branch
                # has had this guard since the dispatch ledger, and the branch above it never did.
                if spawn_cap and spawned >= spawn_cap:
                    # The window stays DUE: `take_due` advanced it, and a cap that consumed the
                    # window would silently drop the firing rather than defer it.
                    fired.append({"schedule": s["id"], "deferred": "script spawn cap"})
                    continue
                try:
                    out = self._fire_recurring(s)
                    spawned += 1
                    fired.append(out)
                except Exception as e:  # one bad row must not end the organization's heartbeat
                    self.schedules.record_outcome(s["id"], False)
                    fired.append({"schedule": s["id"], "error": str(e)})
                continue
            if foreground:
                # A WAKE WHOSE EMPLOYEE CANNOT CLAIM IS SKIPPED, NOT CRASHED INTO. The wake path
                # called `dispatch` with no check on the employee's status, and `claim` raises
                # `TransitionError` for anyone who is not active -- so every wake for a paused or
                # retired employee ended as a CRASHED dispatch. MEASURED LIVE 2026-11-24: **27
                # enabled schedules** point at employees who cannot claim (25 probation, 2 paused),
                # two of them on a 15-minute cron, so the estate was manufacturing a crash every
                # fifteen minutes and `dispatch.crashed` was an error on the doctor's board.
                #
                # A probation employee is not "inactive" for claiming -- the status means the
                # probation review has not confirmed them, and `_probation_reviews` is the loop
                # that settles it. What they may not do is what the crash was actually about, so
                # the check is the claim's own precondition: `active`. A skipped wake is recorded
                # as a refusal with the reason, which is what objective 5 asks for, rather than as
                # a crash that reads as a broken harness.
                _emp = self.wconn.execute(
                    "SELECT status FROM employees WHERE id=?", (s["employee_id"],)).fetchone()
                if _emp is not None and _emp["status"] != "active":
                    if foreground:
                        _did = self.begin_dispatch(None, s["employee_id"], s["stage"])
                        self.record_dispatch(
                            _did, "refused",
                            f"{_emp['status']}: this employee cannot claim work, so the wake "
                            f"was skipped (set them active, or disable the schedule)")
--- lines 5625-5650 ---
        a refusal still names the mode that stopped it.

        Default FALSE, and it stays false: the heartbeat imports the working tree, so a flag nobody
        tested must not start lifting ceilings on the next tick. Enabling it is a Chair act.
        """
        return self.config.get("budget", {}).get("unlimited") is True

    def script_spawn_cap(self) -> int:
        """How many script stages may be in flight at once (`[budget] script_spawn_cap`).

        0 means NO CAP -- the default, and what `unlimited` reports so the ceiling is lifted rather
        than set to a number that would still bind. A tested version of this feature once returned a
        real cap the tick never read; the guard that caught it asserts the tick consults this.
        """
        if self.unlimited():
            return 0
        # DEFAULT 8, NOT 0. `0` is the operator's explicit "unbounded", so a default of 0 would
        # mean an instance that declares nothing silently loses the bound -- the fail-open
        # direction this must not go. The default is a real number.
        cap = self.config.get("budget", {}).get("max_script_spawns_per_tick", 8)
        try:
            return max(0, int(cap))
        except (TypeError, ValueError):
            return 0

    def over_budget(self) -> list[str]:
