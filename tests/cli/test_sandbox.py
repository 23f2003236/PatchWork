"""Host-side runner policy tests. No Docker service needed."""

import subprocess
import unittest
from unittest.mock import patch

from patchwork.contract import Blocked
from patchwork.sandbox import DockerRunner, check_evidence


class SandboxTests(unittest.TestCase):
    def test_no_arbitrary_checks_or_paths(self):
        for check, path in (
            ("shell", "app.py"),
            ("pytest", "../x.py"),
            ("pytest", ".env"),
            ("pytest", "/outside.py"),
            ("pytest", "dir\\x.py"),
        ):
            with self.subTest(check=check, path=path), patch("subprocess.run") as run:
                with self.assertRaises(Blocked):
                    DockerRunner().check(check, {path: b"pass\n"})
                run.assert_not_called()

    def test_image_is_frozen_and_input_is_stdin_only(self):
        image = "sha256:" + "a" * 64
        runner = DockerRunner()
        inspected = subprocess.CompletedProcess([], 0, image.encode())
        done = subprocess.CompletedProcess([], 0, b'{"outcome":"PASS"}')
        with patch("patchwork.sandbox.docker", side_effect=[inspected, done, done]) as docker:
            for _ in range(2):
                runner.check("ruff", {"private.py": b"pass\n"})
            self.assertEqual(docker.call_count, 3)
            args = docker.call_args.args
            for flag in (
                "--network=none",
                "--read-only",
                "--cap-drop=ALL",
                "--user=65534:65534",
                "--security-opt=no-new-privileges",
                "--pull=never",
                "--memory=512m",
                "--pids-limit=64",
                "--cpus=1",
                "--rm",
            ):
                self.assertIn(flag, args)
            self.assertEqual(args[-1], image)
            self.assertNotIn("private.py", str(args))
            self.assertIn(b"private.py", docker.call_args.kwargs["data"])
            self.assertFalse(
                any(flag.startswith(("--volume", "--mount", "--privileged")) for flag in args)
            )

    def test_broken_docker_has_no_host_fallback(self):
        with (
            patch("subprocess.run", side_effect=FileNotFoundError) as run,
            self.assertRaisesRegex(Blocked, "DOCKER_UNAVAILABLE"),
        ):
            DockerRunner().check("pytest", {"test_a.py": b"pass\n"})
        run.assert_called_once()
        self.assertEqual(run.call_args.args[0][:3], ["docker", "image", "inspect"])

    def test_no_missing_or_ambiguous_evidence(self):
        for body in (
            b"",
            b"{}",
            b'{"outcome":"PASS"}',
            b'{"outcome":"PASS","outcome":"PASS"}',
            b'{"outcome":"PASS","count":0}',
            b'{"outcome":"ISOLATION_FAILED"}',
        ):
            with self.subTest(body=body), self.assertRaises(Blocked):
                check_evidence("pytest", body)
