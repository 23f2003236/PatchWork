import unittest
from unittest.mock import patch

from patchwork.contract import Blocked
from patchwork.sandbox import DockerRunner
from scripts.review_cases import FRESH, manifest
from scripts.reviewer_study import study, summarize


class StudyTests(unittest.TestCase):
    def test_pinned_inputs(self):
        self.assertEqual(len(manifest()), 30)
        self.assertEqual(sum(c.category == "policy" for c in FRESH), 7)
        for c in FRESH:
            self.assertEqual(len(c.proposals), 1)
            self.assertNotEqual(c.test(c.hidden), c.test([c.visible]))

    def test_preflight_failure_schedules_nothing(self):
        runner = DockerRunner()
        runner.image = "test"
        with (
            patch.object(runner, "check", side_effect=Blocked("CHECK_TIMEOUT")),
            patch("scripts.reviewer_study.assess") as score,
        ):
            with self.assertRaisesRegex(Blocked, "CHECK_TIMEOUT"):
                study(runner)
            score.assert_not_called()

    def test_counts_including_failed_checks(self):
        rows = [
            {"expected": target, "guarded": {"passed": response}}
            for target, response in [(True, True), (False, False), (True, False), (False, True)]
        ]
        metrics = summarize(rows + [{"error": "CHECK_TIMEOUT"}], "guarded")
        self.assertEqual(
            metrics,
            {
                "accept_correct": 1,
                "reject_correct": 1,
                "false_accept": 1,
                "false_reject": 1,
                "unscored": 1,
                "scheduled": 5,
                "correct": 2,
            },
        )
