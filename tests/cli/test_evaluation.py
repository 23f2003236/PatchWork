"""Offline scoring and fixture contracts, without executing fixture source."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from patchwork.contract import Blocked
from patchwork.evaluation import CASES, evaluate, inputs, summarize
from patchwork.sandbox import DockerRunner
from patchwork.verification import Verification


class EvaluationTests(unittest.TestCase):
    def test_fixtures_rebuild_without_oracle_in_snapshot(self):
        self.assertEqual(len({case.name for case in CASES}), 5)
        for case in CASES:
            with self.subTest(case=case.name), tempfile.TemporaryDirectory() as tmp:
                options = inputs(case, Path(tmp), DockerRunner())
                session = Verification(**options)
                self.assertEqual(session.files, case.files())
                self.assertNotIn(case.test(case.hidden), session.files.values())
                self.assertNotEqual(case.test(case.hidden), session.test)
                self.assertEqual(session.implement(session.start()), "test")

    def test_failed_preflight_stops_before_scheduling(self):
        runner = DockerRunner()
        runner.image = "test"
        with patch.object(runner, "check", side_effect=Blocked("CHECK_TIMEOUT")):
            result = evaluate(runner)
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["reason"], "CHECK_TIMEOUT")
        self.assertEqual(result["preflight_case"], CASES[0].name)
        self.assertEqual(result["runs"], [])

    def test_hidden_failure_and_timeout_stay_in_denominator(self):
        first = {"failure": "PYTEST_FAILED", "checks": [{"check": "pytest", "outcome": "FAIL"}]}
        second = {"checks": [{"check": "pytest", "outcome": "PASS"}]}
        metrics = summarize(
            [
                {
                    "status": "VERIFIED",
                    "oracle": "PASS",
                    "seconds": 1,
                    "attempts": [first, second],
                    "success": True,
                },
                {
                    "status": "VERIFIED",
                    "oracle": "FAIL",
                    "seconds": 5,
                    "attempts": [second],
                    "success": False,
                },
                {
                    "status": "BLOCKED",
                    "reason": "CHECK_TIMEOUT",
                    "oracle": "NOT_RUN",
                    "seconds": 30,
                    "attempts": [],
                    "success": False,
                },
            ]
        )
        self.assertEqual(
            (metrics["success"], metrics["scheduled"], metrics["verified"]), (1, 3, 2)
        )
        self.assertEqual((metrics["first_failed"], metrics["recovered"]), (1, 1))
        self.assertEqual((metrics["comparable"], metrics["regressions"]), (3, 1))
        self.assertEqual((metrics["median_s"], metrics["p95_s"]), (5, 30))
        self.assertEqual(metrics["blocked"], {"CHECK_TIMEOUT": 1})
