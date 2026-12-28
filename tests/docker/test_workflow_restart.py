"""End-to-end checkpoint recovery in three separate CLI processes."""

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


class RestartTests(unittest.TestCase):
    def test_pause_and_restart_after_first_candidate_check(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        command = [
            sys.executable,
            "-m",
            "patchwork",
            "workflow",
            "--repo",
            "examples/cart",
            "--task",
            "Fix item total",
            "--file",
            "pricing.py",
            "--proposal",
            "examples/cart-first.json",
            "--regression",
            "examples/cart-regression.py",
            "--expect",
            "quantity total",
            "--mypy",
            "--run-id",
            "integration",
            "--state-dir",
            str(folder),
            "--json",
        ]

        def invoke(*args):
            result = subprocess.run(
                [*command, *args], capture_output=True, cwd=ROOT, timeout=180, check=False
            )
            self.assertEqual(result.returncode, 0, (result.stdout, result.stderr))
            return json.loads(result.stdout)

        original = (ROOT / "examples/cart/pricing.py").read_bytes()
        paused = invoke("--pause-after", "test")
        self.assertEqual((paused["status"], paused["next"]), ("PAUSED", "repair"))
        resumed = invoke("--resume")
        self.assertEqual(resumed["status"], "WAITING_APPROVAL")
        self.assertEqual(resumed["attempts"][0], paused["attempts"][0])
        self.assertEqual(
            resumed["review"]["patch_sha256"], resumed["candidate"]["patch_sha256"]
        )
        self.assertEqual(resumed, invoke("--resume"))
        self.assertEqual(original, (ROOT / "examples/cart/pricing.py").read_bytes())
        with closing(sqlite3.connect(folder / "run-integration.sqlite")) as db:
            self.assertEqual(db.execute("SELECT COUNT(result) FROM effects").fetchone(), (9,))
