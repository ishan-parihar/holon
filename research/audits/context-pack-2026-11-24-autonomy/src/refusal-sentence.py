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
        not refuse this dispatch and must not be named as though it had.
        """
        backed_now = set(self.backed_off())
        gated_now = self._gated_modes(backed_now)
        narrowed = self._claimable_for(employee_id, stage, backed_now)
        # WAS THE BREAKER ACTUALLY WHAT REFUSED THIS DISPATCH? `narrowed` is the with-gates answer
        # and nothing read the without-gates one, so "not narrowed" was treated as "the breaker held
        # it" -- true whenever the queue was empty AND any unrelated subject anywhere was gated,
        # which is nearly always (57 gates on the live estate). The comparison is the whole question:
        # if the employee could claim the same nothing without the gates, the gate did not refuse
        # this dispatch and must not be named as though it had. MEASURED 2026-11-24 by the
        # autonomy-pack reviewer; reproduced synthetically with an empty queue and zero gates.
        _without = (self._claimable_for(employee_id, stage, set())
                    if (gated_now and not narrowed) else None)
        # The breaker is the cause ONLY IF the work existed and the gates are what removed it:
        # `_without` true and `narrowed` false. A queue that was empty either way is not a gate's
        # doing, and naming one there is the defect this whole function exists to prevent.
        if gated_now and not narrowed and _without:
            if "circuit breaker" not in why:
                return ("the only work it could claim is held by the circuit breaker "
                        f"({', '.join(sorted(gated_now))})")
            return why
        if not narrowed:
            # SAY WHETHER THE BREAKER WAS EVEN IN THE ROOM. This branch is reached whenever the
            # employee's own queue held nothing claimable -- which is usually just an empty queue --
            # and it hardcoded "once the circuit breaker's holds are subtracted" whether or not any
            # subject was gated. With 57 gates on the live estate the phrase was usually true by
            # accident, and with none gated it asserted a hold nobody made. MEASURED 2026-11-24 by
            # the autonomy-pack reviewer, then reproduced synthetically: an employee with no claimable
            # work and an estate with ZERO gates was told no ready stage was free "once the circuit
            # breaker's holds are subtracted". An unactionable cause for an actionable emptiness sends
            # the operator to the breaker to fix something the breaker did not do.
            # AND DO NOT NAME THE BREAKER WHEN IT HOLDS NOTHING. A sentence that says
            # "nothing is breaker-held right now" still tells the reader to go look at the breaker.
            # The empty queue is the whole finding; say only that.
            return (f"{why}; no ready {stage or 'requested'} stage is free for this employee")
        return why
