"""Real Linux Docker checks on owned fixtures. No target imports on the host."""

import json
import os
import subprocess
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from patchwork.contract import Blocked
from patchwork.sandbox import DockerRunner

ROOT = Path(__file__).resolve().parents[2]


class IntegrationTests(unittest.TestCase):
    def test_real_isolation_and_check_errors(self):
        runner = DockerRunner()
        case = b"""
import os
from pathlib import Path

def test_bounds():
    assert os.geteuid() == 65534
    assert "PATCHWORK_CANARY_TOKEN" not in os.environ
    assert set(os.listdir("/sys/class/net")) == {"lo"}
    assert not Path("/var/run/docker.sock").exists()
    assert os.statvfs("/").f_flag & os.ST_RDONLY
    assert Path("/sys/fs/cgroup/pids.max").read_text().strip() == "64"
"""
        with patch.dict(os.environ, PATCHWORK_CANARY_TOKEN="dummy"):
            self.assertEqual(
                runner.check("pytest", {"test_limits.py": case})["outcome"], "PASS"
            )
        for source in (
            b"def test_empty():\n    import pytest\n    pytest.skip()\n",
            b"import unavailable_module\n",
            b"pass\n",
        ):
            with self.subTest(source=source), self.assertRaisesRegex(Blocked, "CHECK_ERROR"):
                runner.check("pytest", {"test_errors.py": source})
        self.assertEqual(runner.check("ruff", {"a.py": b"import os\n"})["outcome"], "FAIL")
        self.assertEqual(runner.check("mypy", {"a.py": b'x: int = "bad"\n'})["outcome"], "FAIL")

    def test_timeout_removes_only_its_own_container(self):
        runner = DockerRunner(timeout=3)
        token = uuid.uuid4()
        with (
            patch("patchwork.sandbox.uuid.uuid4", return_value=token),
            self.assertRaisesRegex(Blocked, "CHECK_TIMEOUT"),
        ):
            runner.check(
                "pytest",
                {"test_slow.py": b"def test_slow():\n    import time\n    time.sleep(60)\n"},
            )
        remaining = subprocess.check_output(
            ["docker", "ps", "-aq", "--filter", f"name=^/patchwork-{token.hex}$"]
        )
        self.assertEqual(remaining.strip(), b"")

    def test_repair_and_exhaustion(self):
        target = ROOT / "examples/cart"

        def tree():
            return {p: p.read_bytes() for p in target.rglob("*") if p.is_file()}

        before = tree()
        with tempfile.TemporaryDirectory() as folder:

            def run(regression, code):
                proc = subprocess.run(
                    [
                        "patchwork",
                        "verify",
                        "--repo",
                        target,
                        "--file",
                        "pricing.py",
                        "--task",
                        "Fix item total",
                        "--proposal",
                        ROOT / "examples/cart-first.json",
                        "--regression",
                        regression,
                        "--expect",
                        "quantity total",
                        "--mypy",
                        "--json",
                    ],
                    capture_output=True,
                    cwd=folder,
                    timeout=240,
                    check=False,
                )
                self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
                return json.loads(proc.stdout)

            good = run(ROOT / "examples/cart-regression.py", 0)
            self.assertTrue(good["verified"])
            self.assertEqual(good["baseline"][-1]["line"], 5)
            self.assertEqual(good["baseline"][-1]["file"], "test_patchwork_regression.py")
            self.assertEqual(good["attempts"][0]["failure"], "REGRESSION_FAILED")
            self.assertEqual(good["attempts"][1]["source"], "operator_search")
            self.assertIn("+    return unit_price * quantity", good["candidate"]["diff"])
            impossible = Path(folder) / "impossible.py"
            impossible.write_text(
                'def test_stop():\n    assert False, "quantity total"\n', encoding="utf-8"
            )
            bad = run(impossible, 3)
            self.assertFalse(bad["verified"])
            self.assertEqual(bad["reason"], "ATTEMPT_LIMIT")
            self.assertEqual(len(bad["attempts"]), 3)
        self.assertEqual(tree(), before)
