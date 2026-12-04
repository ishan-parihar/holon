"""C3: a doctor finding carries the remedy the console may press.

The Health pane used to render `check` and `message` only, so the Chair saw an error with no
button beside it and the one offered act was "Run doctor" -- a re-read, not a repair.

The guard that matters is the CROSS-CHECK, not the wording of the map: a remedy the pane can show
must be an action the POST path actually dispatches, or the button is a dead one that reports
"no such action" on the first press. The second guard is the negative: an unlisted check must stay
text, because a confident button beside an error it cannot fix is worse than no button.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "adapters" / "web"))

import holon_web  # noqa: E402


DOCTOR = {"findings": [
    {"check": "smoke.critical", "severity": "error", "message": "redis is down"},
    {"check": "bylaws.stale", "severity": "warning", "message": "the registry is behind"},
    {"check": "schedule.dead", "severity": "warning", "message": "a wake names a dead path"},
]}


class AHealthFindingCarriesItsOwnRemedy(unittest.TestCase):
    def _health(self):
        with mock.patch.object(holon_web, "_run", return_value=(1, json.dumps(DOCTOR))):
            return holon_web._default_reads()["health"]()

    def test_a_mapped_finding_offers_a_button_and_an_unlisted_one_does_not(self):
        rows = {r["check"]: r for r in self._health()}
        self.assertEqual(["smoke"], rows["smoke.critical"]["actions"][0]["argv"])
        self.assertEqual(["bylaws", "sync"], rows["bylaws.stale"]["actions"][0]["argv"])
        self.assertNotIn("actions", rows["schedule.dead"],
                         "an unlisted check got a button the kernel may not be able to honour")

    def test_every_offered_remedy_is_an_action_the_console_dispatches(self):
        actions = holon_web._default_actions()
        offered = {tuple(remedy[2]) for remedy in holon_web._HEALTH_REMEDY.values()}
        self.assertTrue(offered, "the pane offers nothing, which is the gap this row closes")
        for argv in offered:
            # `Handler.do_POST` keys on `" ".join(argv[:2])`; this is that same expression.
            self.assertIn(" ".join(list(argv)[:2]), actions,
                          f"{argv} renders a button, but /api/act has no handler for it")

    def test_the_health_pane_still_answers_a_doctor_that_cannot_be_read(self):
        with mock.patch.object(holon_web, "_run", return_value=(1, "not json")):
            rows = holon_web._default_reads()["health"]()
        self.assertEqual("health.unreadable", rows[0]["check"])
