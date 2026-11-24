def disposition_for(boundary: str, failure_class: str | None) -> tuple[str, int]:
    """What to do about a failure, and how many attempts it gets first.

    Returns `(mode, retry_budget)`. The boundary decides the mode; the class only picks the budget
    inside `execution`, because the class is absent on most failures and the boundary never is.

    A boundary this build does not know is refused rather than guessed: a silent default here would
    put an unknown failure mode into the breaker's rows, and a row with a mode nothing reads is a
    failure nobody sees.
    """
    if boundary not in vocab.BREAKER_BOUNDARIES:
        raise ValueError(f"{boundary!r} is not a breaker boundary; it must be one of "
                         f"{vocab.BREAKER_BOUNDARIES}")
    if boundary == "dispatch":
        # A DISPATCH CRASH gets ONE retry, not zero. The distinction is what the failure IS: an
        # operational REFUSAL is a condition that will still hold on the next attempt (a spent
        # allowance, an active backoff), so spending an attempt on it buys nothing. A CRASH is an
        # event -- the process raised -- and a single crash is not a pattern. Measured live
        # 2026-11-21: exactly 6 crashes all-time on 3 schedules, all on one day, each a single
        # event; budget 0 would have gated all three permanently on the first crash, and nothing
        # would ever clear them because a gate must not open on a clock.
        #
        # One retry lets a transient crash pass while a schedule that crashes again is gated --
        # which is the shape the breaker is for. Note the recorder only routes CRASHES here; a
        # refusal is deliberately not recorded at all (see `Kernel.record_dispatch`).
        return "operational", 1
    if boundary == "contract_rubric":
        return "rubric", max(0, vocab.BREAKER_THRESHOLDS["rubric"] - 1)
    if boundary == "verification_efficacy":
        return "efficacy", 0
    # execution: the class chooses the budget.
    cls = failure_class or None
    if cls in ("permission", "missing_dependency", "invalid_configuration", "tools_refused"):
        return "operational", 0
    if cls == "command_error":
        # It ran, and reported failure. A second attempt is the same command failing the same way,
        # so this is efficacy: no retry, a rework.
        return "efficacy", 0
    if cls in ("route_timeout", "deadline", "no_output"):
        return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)
    # NULL and 'unknown': ONE retry, not zero. FOUND BY THE ROUND-32 REVIEW (S1): with zero, the
    # FIRST unclassified failure gates, and a NULL class has no `[breaker] class_checks` key, so
    # `check_id` is None and `enter_probing` refuses it -- the gate cannot auto-re-arm and only the
    # Chair's release clears it. MEASURED 2026-11-20: 615 of 758 failed runs on this estate (81.1%)
    # frozen by a single hiccup the classifier could not name. RE-MEASURED 2026-11-24: 19 of 912
    # (2.1%) -- the classifier now names 97.9% of failures, so the population this guards is small
    # and the 81.1% is history, not a live property. Dated because a review round read the
    # undated figure as current and reported the 81.1% as an open defect. The absence of a class is the classifier's
    # SILENCE, not evidence of a broken automation, so it gets the benefit of the doubt. Not three
    # either: a pattern of unclassified failures is still a pattern, and two in a row stops.
    if cls is None or cls == "unknown":
        return "agent", 1
    # Any OTHER class: a real, named cause the disposition above did not claim. It keeps the
    # class's own budget rather than a guess.
    return "agent", max(0, vocab.BREAKER_THRESHOLDS["agent"] - 1)

