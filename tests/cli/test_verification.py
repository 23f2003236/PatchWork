"""Exercise orchestration with fixed evidence. No inspected code executes here."""

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from patchwork.cli import arguments, proposal_report
from patchwork.contract import Blocked, digest
from patchwork.sandbox import REGRESSION
from patchwork.verification import verify

EXAMPLES = Path(__file__).resolve().parents[2] / "examples"
FIRST = (EXAMPLES / "cart-first.json").read_text()
GOOD = (EXAMPLES / "cart-response.json").read_text()


class FakeRunner:
    image = "fixture"

    def __init__(self, *outcomes):
        self.outcomes = iter(outcomes)
        self.calls = []

    def check(self, name, files, expected):
        self.calls.append((name, files, expected))
        outcome = next(self.outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return {"check": name, "outcome": outcome, "suite": name}


class VerificationTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.folder / "cart"
        shutil.copytree(EXAMPLES / "cart", self.root)
        self.regression = EXAMPLES / "cart-regression.py"

    def check(self, runner, initial=FIRST, repairs=()):
        return verify(
            self.root,
            "Fix item total",
            ["pricing.py"],
            self.regression,
            "quantity total",
            initial,
            repairs=list(repairs),
            mypy=False,
            runner=runner,
        )

    def proposal(self):
        return proposal_report(
            arguments(
                [
                    "propose",
                    "--repo",
                    str(self.root),
                    "--file",
                    "pricing.py",
                    "--task",
                    "Fix item total",
                    "--response",
                    str(EXAMPLES / "cart-response.json"),
                ]
            )
        )

    def test_evidence_digest_covers_both_success_and_blocked_reports(self):
        for outcomes in (
            ("PASS", "PASS", "EXPECTED_FAILURE", "PASS", "PASS", "PASS"),
            ("FAIL",),
        ):
            report = self.check(FakeRunner(*outcomes), json.dumps(self.proposal()))
            self.assertEqual(report["verified"], len(outcomes) == 6)
            fingerprint = report.pop("evidence_sha256")
            self.assertEqual(fingerprint, digest(json.dumps(report, sort_keys=True).encode()))

    def test_stale_and_modified_proposals(self):
        report = self.proposal()
        bad = dict(report, diff="tampered")
        result = self.check(FakeRunner("PASS", "PASS", "EXPECTED_FAILURE"), json.dumps(bad))
        self.assertEqual(result["reason"], "PATCH_MISMATCH")
        file = self.root / "pricing.py"
        file.write_bytes(file.read_bytes() + b"# new revision\n")
        self.assertEqual(
            self.check(FakeRunner(), json.dumps(report))["reason"], "STALE_PROPOSAL"
        )

    def test_baseline_blocks_before_repair(self):
        for outcomes, code in (
            (["FAIL"], "BASELINE_FAILED"),
            (["PASS", "FAIL"], "BASELINE_FAILED"),
            (["PASS", "PASS", "PASS"], "NOT_REPRODUCED"),
            (["PASS", "PASS", "FAIL"], "NOT_REPRODUCED"),
            ([Blocked("CHECK_TIMEOUT")], "CHECK_TIMEOUT"),
        ):
            report = self.check(FakeRunner(*outcomes))
            self.assertFalse(report["verified"])
            self.assertEqual(report["reason"], code)
            self.assertEqual(report["attempts"], [])

    def test_repeat_from_original_and_keep_regression_independent(self):
        runner = FakeRunner("PASS", "PASS", "EXPECTED_FAILURE", "FAIL", "PASS", "PASS", "PASS")
        result = self.check(runner)
        self.assertEqual(result["status"], "VERIFIED")
        self.assertEqual(result["candidate"]["attempt"], 2)
        self.assertIn("+    return unit_price * quantity", result["candidate"]["diff"])
        self.assertIn(b" - ", runner.calls[3][1]["pricing.py"])
        self.assertIn(b" * ", runner.calls[4][1]["pricing.py"])
        for check, files, _ in runner.calls:
            self.assertEqual(REGRESSION in files, check == "regression")
            self.assertEqual(
                files["tests/test_pricing.py"],
                (self.root / "tests/test_pricing.py").read_bytes(),
            )
        self.assertIn(b" + ", (self.root / "pricing.py").read_bytes())

    def test_rejected_edits_consume_attempts(self):
        rejected = json.dumps({**json.loads(FIRST), "edits": []})
        runner = FakeRunner("PASS", "PASS", "EXPECTED_FAILURE")
        report = self.check(runner, rejected, [rejected, rejected])
        self.assertEqual(report["reason"], "ATTEMPT_LIMIT")
        self.assertEqual(len(report["attempts"]), 3)
        self.assertEqual(len(runner.calls), 3)

    def test_repair_replay_still_validates_scope(self):
        bad = json.loads(GOOD)
        bad["edits"][0]["path"] = "tests/test_pricing.py"
        report = self.check(
            FakeRunner("PASS", "PASS", "EXPECTED_FAILURE", "FAIL"),
            repairs=[json.dumps(bad), GOOD],
        )
        self.assertEqual(report["reason"], "OUT_OF_SCOPE")
        self.assertEqual(len(report["attempts"]), 2)

    def test_infrastructure_error_is_terminal(self):
        report = self.check(
            FakeRunner("PASS", "PASS", "EXPECTED_FAILURE", Blocked("CHECK_TIMEOUT")),
            repairs=[GOOD],
        )
        self.assertEqual(report["reason"], "CHECK_TIMEOUT")
        self.assertEqual(len(report["attempts"]), 1)

    def test_invalid_regression_and_partial_snapshot(self):
        self.regression = self.root / "pricing.py"
        self.assertEqual(self.check(FakeRunner())["reason"], "INVALID_REGRESSION")
        (self.root / "broken.py").write_bytes(b"def broken(:")
        self.assertEqual(self.check(FakeRunner())["reason"], "INCOMPLETE_SNAPSHOT")
