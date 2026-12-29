"""Check the frozen split and scoring rules without executing any case code."""

import json
import tempfile
import unittest
from collections import Counter
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from patchwork.contract import Blocked
from patchwork.evaluation import evaluate, inputs, paired, summarize
from patchwork.heldout import HELDOUT, MIX, manifest
from patchwork.pilot import CASES
from patchwork.sandbox import DockerRunner
from patchwork.verification import Verification, fingerprint
from scripts.scorecard import REFERENCE, audit


class HeldOutTests(unittest.TestCase):
    def setUp(self):
        self.runner = DockerRunner()
        self.runner.image = "test"

    def test_exact_split_and_pins(self):
        records = manifest()
        self.assertEqual(len(records), 30)
        self.assertEqual(Counter(c.category for c in HELDOUT), MIX)
        self.assertEqual(len({r["snapshot_sha256"] for r in records}), 30)
        self.assertFalse({c.name for c in CASES} & {c.name for c in HELDOUT})
        for case, record in zip(HELDOUT, records, strict=True):
            self.assertEqual(record["snapshot_sha256"], fingerprint(case.files()))
            self.assertEqual(record["allowed"], [case.path])
            self.assertNotEqual(case.visible, case.hidden[0])

    def test_reject_drift_including_oracle_and_replay(self):
        for change in ({"hidden": ("False",)}, {"proposals": ("0",)}, {"issue": "other"}):
            with self.assertRaises(Blocked):
                manifest((replace(HELDOUT[0], **change), *HELDOUT[1:]))

    def test_rebuild_every_input_without_oracle_in_context(self):
        for case in HELDOUT:
            with self.subTest(case=case.name), tempfile.TemporaryDirectory() as tmp:
                opts = inputs(case, Path(tmp), self.runner)
                session = Verification(**opts)
                self.assertEqual(session.files, case.files())
                hidden = case.test(case.hidden)
                self.assertNotIn(hidden, session.files.values())
                self.assertNotEqual(hidden, session.test)
                self.assertEqual(set(session.excerpts), {case.path})
                for expr in (*case.proposals, case.reference):
                    options = {**opts, "initial": case.plan(expr)}
                    current = Verification(**options)
                    self.assertEqual(current.implement(current.start()), "test")
                    self.assertEqual(
                        current.cache[1][2]["test_existing.py"],
                        session.files["test_existing.py"],
                    )

    def test_invalid_reference_stops_both_arms(self):
        with (
            patch.object(self.runner, "check", side_effect=Blocked("CHECK_TIMEOUT")),
            patch("patchwork.evaluation.trial") as run,
        ):
            report = evaluate(self.runner, suite="heldout")
        run.assert_not_called()
        self.assertEqual(report["status"], "BLOCKED")
        self.assertEqual(report["reason"], "CHECK_TIMEOUT")
        self.assertEqual(report["runs"], [])

    def test_scheduling_counts_timeout_and_balances_order(self):
        with (
            patch(
                "patchwork.evaluation.preflight",
                return_value={"localized": False, "top3": False},
            ),
            patch.object(self.runner, "check", side_effect=Blocked("CHECK_TIMEOUT")),
        ):
            result = evaluate(self.runner, suite="heldout")
        self.assertEqual(len(result["runs"]), 60)
        self.assertEqual(len({r["run_id"] for r in result["runs"]}), 60)
        self.assertEqual([r["strategy"] for r in result["runs"][::2]], ["loop", "graph"] * 15)
        self.assertEqual(result["metrics"]["graph"]["blocked"], {"CHECK_TIMEOUT": 30})
        self.assertEqual(result["paired"]["neither"], 30)

    def test_published_report_rejects_a_changed_count_or_substituted_base(self):
        data = json.loads(REFERENCE.read_text(encoding="utf-8"))
        self.assertEqual(len(audit(data)), 60)
        data["metrics"]["graph"]["success"] += 1
        with self.assertRaises(ValueError):
            audit(data)
        data["metrics"]["graph"]["success"] -= 1
        data["runs"][0]["snapshot_sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            audit(data)

    def test_preflight_only_never_schedules_a_run(self):
        with (
            patch(
                "patchwork.evaluation.preflight", return_value={"localized": True, "top3": True}
            ),
            patch("patchwork.evaluation.trial") as run,
        ):
            data = evaluate(self.runner, "heldout", preflight_only=True)
        run.assert_not_called()
        self.assertEqual((data["status"], len(data["fixtures"])), ("READY", 30))

    def test_trial_crash_preserves_schedule_and_scrubs_exception(self):
        with (
            patch(
                "patchwork.evaluation.preflight", return_value={"localized": True, "top3": True}
            ),
            patch("patchwork.evaluation.trial", side_effect=RuntimeError("private path")),
        ):
            data = evaluate(self.runner, "heldout")
        self.assertNotIn("private path", json.dumps(data))
        self.assertEqual(data["metrics"]["loop"]["failed"], {"TRIAL_ERROR": 30})
        self.assertEqual(data["paired"]["neither"], 30)

    def test_paired_counts_and_missing_denominators(self):
        rows = [
            {
                "case": str(i),
                "strategy": s,
                "success": win,
                "attempts": [],
                "oracle": "NOT_RUN",
                "seconds": 1,
                "status": "FAILED",
            }
            for i, pair in enumerate(
                [(True, True), (True, False), (False, True), (False, False)]
            )
            for s, win in zip(("loop", "graph"), pair, strict=True)
        ]
        self.assertEqual(
            paired(rows), {"both": 1, "loop_only": 1, "graph_only": 1, "neither": 1}
        )
        with self.assertRaises(Blocked):
            paired(rows[:-1])
        stats = summarize(rows)
        self.assertEqual(stats["scheduled"], 8)
        self.assertIsNone(stats["human_acceptance"])
        self.assertEqual(stats["comparable"], 0)
