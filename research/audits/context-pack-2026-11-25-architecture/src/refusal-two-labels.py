--- lines 4153-4200 ---
    def _gated_modes(self, backed: list[str]) -> set[str]:
        """Which failure MODES the breaker is holding, from a `backed_off()` result.

        `backed_off()` unions the class-blind ladder WITH the breaker's gated subjects, so a refusal
        built from it alone cannot tell "wait longer" from "stopped". Naming the wrong cause is
        worse than naming none: it sends an operator to wait for a stop that waiting cannot lift.
        """
        # The gated SUBJECTS are named in `backed` (task ids), and their modes live on the gate
        # rows -- so the mode is read from the table, not parsed out of an id. Parsing ids is what
        # made the first version return an empty set for a subject that was plainly gated.
        modes: set[str] = set()
        if self.work.breaker is None:
            return modes
        for t in backed or []:
            t = str(t)
            # An entry may be a TASK id or a subject key. `backed_off()` emits task ids, but a
            # caller that already holds `work:w1` must not have it looked up as a task and
            # silently dropped -- that is how the first version returned an empty set for a
            # subject that was plainly gated.
            if ":" in t:
                pairs = [(t, None)]
            else:
                # A BARE ID IS A WORK ID. `backed_off()` emits task ids, but a caller holding
                # `w1` means the work -- and trying only the task lookup made the mode invisible
                # for exactly the input the refusal path passes.
                pairs = breaker.subject_keys_for(self.wconn, t) or [(f"work:{t}", None)]
            for key, _stage in pairs:
                for stg in dict.fromkeys([_stage or "execute", "execute"]):
                    row = self.work.breaker.gate(key, stg)
                    if row is not None:
                        mode = row["mode"] if "mode" in row.keys() else None
                        if mode:
                            modes.add(mode)
        return {m for m in modes if m in vocab.FAILURE_MODES} or modes

    def _refusal_sentence(self, emp: dict, employee_id: str, stage: str | None,
                          why: str) -> str:
        """Finish a refusal sentence, naming the circuit breaker ONLY IF IT HELD THIS BODY.

        `backed_off()` is the ESTATE's gated set, not this employee's, so the arm that used to
        live here fired whenever ANY subject anywhere was gated: MEASURED LIVE 2026-11-24, 37
        subjects holding 244 tasks made 336 refusals in 30 minutes all read "the only work it
        could claim is held by the circuit breaker", naming nine probation and paused employees,
        while 439 tasks were claimable once the gates were subtracted. The sentence sent an
        operator to the breaker for a refusal the breaker had not caused.

        The narrow question is the one `_claimable_for` already answers for the wake arm: is
        there a ready task in this employee's stages that is NOT held? If there is, the gate did
--- lines 5574-5592 ---
    def backed_off(self) -> list[str]:
        """Stages whose runs keep failing wait before the next try: 10 min after reaching the incident
        threshold, doubling with every further failure, at most a day. Retrying a broken harness at
        every wake fixes nothing; the incident does."""
        n0 = int(self.config["healing"]["run_failures_for_incident"])
        out = []
        # THE CLASS-AWARE BREAKER REPLACES THIS LADDER; THE LADDER IS THE FALLBACK FOR AN UNARMED
        # BREAKER. The objective this serves (clause 3) says the breaker replaces the class-blind
        # time ladder, and the two have been running side by side: the ladder computes a set and the
        # breaker computes a set, and `backed_off()` unions them.
        #
        # MEASURED LIVE 2026-11-23: the ladder returned 150 subjects and **all 150 were already in
        # the breaker's `gated_task_ids`** -- it contributed nothing a reader could not get from the
        # breaker, while carrying its own rule (10 min doubling to a day, same base for every class,
        # blind to what kind of subject it is holding). So the union was not belt-and-braces; it was
        # one mechanism's answer with a second, blinder mechanism's answer mixed in, and the refusal
        # text had to guess which produced a given id.
        #
        # The ladder is kept, not deleted, because `healing.breaker_enabled` defaults to FALSE: with
