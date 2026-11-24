def _runs_a_holon_command(body: str) -> bool:
    """Does this unit's body actually INVOKE a `holon` executable?

    MEASURED 2026-11-24: the test was `"holon " in body or "/holon/" in body`, and the second
    alternative matched any path under the instance root -- so all five adopted units that run
    `python .../holon/departments/<dept>/scripts/<x>.py` were reported as "runs a `holon`
    command", which is false. The finding is "this WORK is in the wrong tier"; a script that
    happens to live under the instance root is not a `holon` command, and the remedy the message
    names (`holon operation add`) does not apply to it.
    """
    return re.search(r"(?:bin/holon|(?:^|[\s='\"(])holon)\s+[a-z]", body or "") is not None

