"""Recovery contract. Synthetic evidence only, never execute target code here."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from patchwork.contract import Blocked
from patchwork.workflow import JournalRunner, identity, orchestrate, storage

DEMO = Path(__file__).resolve().parents[2] / "examples"


class Runner:
    image = "fixture"

    def __init__(self):
        self.calls = []

    def resolve_image(self):
        return self.image

    def check(self, name, files, expected):
        self.calls.append(name)
        outcome = "PASS"
        if name == "regression" and b" * " not in files["pricing.py"]:
            outcome = "EXPECTED_FAILURE"
        return {"check": name, "outcome": outcome, "suite": name, "count": 1}


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.options = {
            "root": DEMO / "cart",
            "task": "Fix item total",
            "paths": ["pricing.py"],
            "regression": DEMO / "cart-regression.py",
            "expected": "quantity total",
            "initial": (DEMO / "cart-first.json").read_text(),
            "repairs": [],
            "mypy": False,
            "run_id": "restart",
            "state_dir": self.folder,
        }

    def test_restart_after_completed_check(self):
        runner = Runner()
        paused = orchestrate(**self.options, runner=runner, pause_after="baseline")
        self.assertEqual(paused["status"], "PAUSED")
        self.assertEqual(runner.calls, ["pytest"])
        fresh = Runner()
        result = orchestrate(**self.options, runner=fresh, resume=True)
        self.assertEqual(result["status"], "WAITING_APPROVAL")
        self.assertEqual(
            fresh.calls, ["ruff", "regression", "regression", "regression", "pytest", "ruff"]
        )
        self.assertEqual(len(result["attempts"]), 2)
        self.assertTrue(result["review"]["passed"])
        again = Runner()
        self.assertEqual(result, orchestrate(**self.options, runner=again, resume=True))
        self.assertFalse(again.calls)

    def test_committed_result_survives_interruption_before_checkpoint(self):
        first = Runner()
        check = JournalRunner.check

        def crash_after_commit(*args):
            check(*args)
            raise RuntimeError("interrupted")

        with (
            patch.object(JournalRunner, "check", crash_after_commit),
            self.assertRaises(RuntimeError),
        ):
            orchestrate(**self.options, runner=first)
        self.assertEqual(first.calls, ["pytest"])
        second = Runner()
        report = orchestrate(**self.options, runner=second, resume=True)
        self.assertTrue(report["verified"])
        self.assertEqual(second.calls[0], "ruff")
        self.assertEqual(len(first.calls + second.calls), 7)
        evidence = report.pop("evidence_sha256")
        self.assertEqual(evidence, identity(report))

    def test_unknown_result_never_retried(self):
        with (
            patch.object(Runner, "check", side_effect=RuntimeError("lost")),
            self.assertRaises(RuntimeError),
        ):
            orchestrate(**self.options, runner=Runner())
        second = Runner()
        report = orchestrate(**self.options, runner=second, resume=True)
        self.assertEqual(report["reason"], "UNCERTAIN_CHECK")
        self.assertFalse(second.calls)
        self.assertFalse(report["verified"])

    def test_corrupt_committed_effect_is_blocked(self):
        from contextlib import closing

        check = JournalRunner.check

        def crash(*args):
            check(*args)
            raise RuntimeError("lost")

        with patch.object(JournalRunner, "check", crash), self.assertRaises(RuntimeError):
            orchestrate(**self.options, runner=Runner())
        with closing(sqlite3.connect(self.folder / "run-restart.sqlite")) as db:
            db.execute("UPDATE effects SET result='{}'")
            db.commit()
        runner = Runner()
        result = orchestrate(**self.options, runner=runner, resume=True)
        self.assertEqual(result["reason"], "INVALID_EFFECT")
        self.assertFalse(runner.calls)

    def test_resume_requires_identical_inputs_and_image(self):
        runner = Runner()
        with self.assertRaisesRegex(Blocked, "RUN_NOT_FOUND"):
            orchestrate(**self.options, runner=runner, resume=True)
        orchestrate(**self.options, runner=runner, pause_after="test")
        runner.calls.clear()
        with self.assertRaisesRegex(Blocked, "RUN_EXISTS"):
            orchestrate(**self.options, runner=runner)
        for changes in (
            {"mypy": True},
            {"task": "Other"},
            {"initial": self.options["initial"] + " "},
            {"repairs": ["{}"]},
            {"expected": "other"},
        ):
            with self.assertRaisesRegex(Blocked, "INPUT_CHANGED"):
                orchestrate(**(self.options | changes), runner=runner, resume=True)
        runner.image = "changed"
        with self.assertRaisesRegex(Blocked, "INPUT_CHANGED"):
            orchestrate(**self.options, runner=runner, resume=True)
        self.assertFalse(runner.calls)
        for path in self.folder.iterdir():
            data = path.read_bytes()
            for private in (b"Fix item total", b"return unit_price", b"quantity total"):
                self.assertNotIn(private, data)

    def test_storage_and_exclusive_writer(self):
        runner = Runner()
        for changes in ({"run_id": "../a"}, {"state_dir": self.options["root"]}):
            with self.assertRaises(Blocked):
                orchestrate(**(self.options | changes), runner=runner)
        with (
            storage(self.folder, self.options["root"], "restart"),
            self.assertRaisesRegex(Blocked, "RUN_BUSY"),
        ):
            orchestrate(**self.options, runner=runner)
        self.assertFalse(runner.calls)

    def test_changed_base_or_regression_stops_before_execution(self):
        import shutil

        root = shutil.copytree(self.options["root"], self.folder / "cart")
        regression = self.folder / "regression.py"
        regression.write_bytes(self.options["regression"].read_bytes())
        self.options.update(root=root, regression=regression)
        runner = Runner()
        orchestrate(**self.options, runner=runner, pause_after="implement")
        runner.calls.clear()
        for path in (root / "pricing.py", root / "tests/test_pricing.py", regression):
            data = path.read_bytes()
            path.write_bytes(data + b"# changed\n")
            with self.assertRaisesRegex(Blocked, "INPUT_CHANGED"):
                orchestrate(**self.options, runner=runner, resume=True)
            path.write_bytes(data)
        self.assertFalse(runner.calls)
        self.assertTrue(orchestrate(**self.options, runner=runner, resume=True)["verified"])

    def test_review_policy_is_bound_to_checkpoint_and_default_is_guarded(self):
        proposal = json.loads(self.options["initial"])
        proposal["edits"][0]["after"] = "    return abs(unit_price * quantity)"
        self.options.update(initial=json.dumps(proposal))
        current = orchestrate(**self.options, runner=Runner())
        self.assertEqual(current["status"], "WAITING_APPROVAL")
        with self.assertRaisesRegex(Blocked, "INPUT_CHANGED"):
            orchestrate(**self.options, runner=Runner(), resume=True, legacy=True)
        self.options.update(run_id="old-policy")
        legacy = orchestrate(**self.options, runner=Runner(), legacy=True)
        self.assertFalse(legacy["verified"])
        self.assertEqual(legacy["review"]["findings"][0]["code"], "NEW_IMPORT_OR_CALL")

    def test_review_blocks_new_calls_and_suppression(self):
        proposal = json.loads(self.options["initial"])
        proposal["edits"][0]["after"] = "    return int(unit_price * quantity)  # noqa"
        self.options.update(initial=json.dumps(proposal))
        report = orchestrate(**self.options, runner=Runner())
        self.assertEqual(report["reason"], "NO_REPAIR")
        self.assertEqual(
            {f["code"] for f in report["review"]["findings"]},
            {"NEW_IMPORT_OR_CALL", "CHECK_SUPPRESSION"},
        )

    def test_review_has_no_extra_budget_and_keeps_findings(self):
        proposal = json.loads(self.options["initial"])
        proposal["edits"][0]["after"] = "    return 36  # * "
        text = json.dumps(proposal)
        self.options.update(initial=text, repairs=[text, text])
        report = orchestrate(**self.options, runner=Runner())
        self.assertEqual(report["reason"], "ATTEMPT_LIMIT")
        self.assertEqual(len(report["attempts"]), 3)
        for attempt in report["attempts"]:
            self.assertEqual(attempt["failure"], "REVIEW_FAILED")
            finding = attempt["review"]["findings"][0]
            self.assertEqual(
                (finding["code"], finding["path"], finding["line"]),
                ("CONSTANT_RETURN", "pricing.py", 3),
            )
        self.assertFalse(report["verified"])
