"""Offline end-to-end proposal and patch boundary tests."""

import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from patchwork.cli import arguments, proposal_report
from patchwork.contract import Blocked, digest
from patchwork.proposal import parse_plan, prepare, preview_patch

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "examples" / "cart"
RESPONSE = ROOT / "examples" / "cart-response.json"


class ProposalTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.repo = self.base / "repo"
        shutil.copytree(DEMO, self.repo)
        self.original = (self.repo / "pricing.py").read_bytes()
        self.example = json.loads(RESPONSE.read_text(encoding="utf-8"))
        self.edit = self.example["edits"][0]
        self.prompt, self.scope = prepare(self.repo, "Fix item total", ["pricing.py"])

    def command(self, *args, expected=0):
        result = subprocess.run(
            [
                "patchwork",
                "propose",
                "--repo",
                self.repo,
                "--task",
                "Fix item total",
                "--file",
                "pricing.py",
                "--json",
                *args,
            ],
            check=False,
            capture_output=True,
            timeout=15,
            cwd=self.base,
        )
        self.assertEqual(result.returncode, expected, result.stderr)
        self.assertEqual(result.stderr, b"")
        return json.loads(result.stdout)

    def test_default_block_preview_and_replay(self):
        original_tree = {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        self.assertEqual(self.command(expected=3), {"status": "BLOCKED", "reason": "OFFLINE"})
        preview = self.command("--preview")
        self.assertEqual(preview["prompt_sha256"], digest(self.prompt.encode()))
        result = self.command("--response", RESPONSE)
        self.assertEqual(result["status"], "PROPOSED")
        self.assertFalse(result["verified"])
        self.assertEqual(result["requests"], 0)
        self.assertEqual(result["plan"], self.example)
        self.assertEqual(result["base_sha256"], {"pricing.py": digest(self.original)})
        self.assertEqual(result["patch_sha256"], digest(result["diff"].encode()))
        self.assertIn("+    return unit_price * quantity", result["diff"])
        self.assertEqual((self.repo / "pricing.py").read_bytes(), self.original)
        self.assertEqual(
            original_tree, {p: p.read_bytes() for p in self.repo.rglob("*") if p.is_file()}
        )

    def test_redaction_and_context_limits(self):
        self.assertNotIn(str(self.repo), self.prompt)
        file = self.repo / "pricing.py"
        file.write_bytes(b'API_KEY = "PRIVATE_MARKER"\n' + self.original)
        prompt, scope = prepare(self.repo, "fix", ["pricing.py"])
        self.assertIn("[REDACTED]", prompt)
        self.assertNotIn("PRIVATE_MARKER", prompt)
        self.edit.update(start=4, end=4)
        with self.assertRaisesRegex(Blocked, "SENSITIVE_DIFF"):
            preview_patch(parse_plan(json.dumps(self.example), scope), scope, self.repo)
        file.write_bytes(b"#" * 13000 + b"\n")
        with self.assertRaisesRegex(Blocked, "CONTEXT_LIMIT"):
            prepare(self.repo, "fix", ["pricing.py"])
        with self.assertRaisesRegex(Blocked, "INVALID_TASK"):
            prepare(self.repo, "API_KEY=PRIVATE_MARKER", ["pricing.py"])

    def test_live_flow_with_synthetic_approval_and_mocked_connection(self):
        from test_providers import setup, success

        env, reviews = setup("groq", prompt=self.prompt)
        review = self.base / "review.json"
        review.write_text(json.dumps(reviews), encoding="utf-8")
        args = arguments(
            [
                "propose",
                "--repo",
                str(self.repo),
                "--task",
                "Fix item total",
                "--file",
                "pricing.py",
                "--approval",
                str(review),
            ]
        )
        with (
            patch.dict(os.environ, env, clear=True),
            patch("http.client.HTTPSConnection") as https,
        ):
            response = https.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = success("groq", json.dumps(self.example)).data
            result = proposal_report(args)
            self.assertEqual(result["provider"], "groq")
            self.assertEqual(result["requests"], 1)
            self.assertNotIn("test-only", json.dumps(result))
            args.task = "Different task"
            with self.assertRaisesRegex(Blocked, "NO_ELIGIBLE_ROUTE"):
                proposal_report(args)
            https.assert_called_once()

    def test_center_window_and_reject_unseen_edits(self):
        (self.repo / "pricing.py").write_bytes(
            b"# earlier\n" * 80 + self.original + b"# later\n" * 80
        )
        prompt, scope = prepare(self.repo, "item total", ["pricing.py"])
        self.assertEqual(len(scope["pricing.py"].lines), 60)
        self.assertIn("def item_total", prompt)
        with self.assertRaisesRegex(Blocked, "INVALID_RANGE"):
            parse_plan(json.dumps(self.example), scope)

    def test_protected_paths_and_link_escape_names(self):
        for name in (
            "../external.py",
            "/tmp/escape.py",
            "C:/file.py",
            r"..\path.py",
            ".github/ci.py",
            "tests/auth.py",
            "app/test_x.py",
            "app/secret_test.py",
            "policy.py",
            "config.py",
            ".env",
            "conftest.py",
        ):
            with self.subTest(name=name), self.assertRaisesRegex(Blocked, "INVALID_SCOPE"):
                prepare(self.repo, "fix", [name])
        with self.assertRaisesRegex(Blocked, "SOURCE_UNAVAILABLE"):
            prepare(self.repo, "fix", ["missing.py"])
        for name in ("../external.py", "tests/test.py", "other.py"):
            self.edit["path"] = name
            with self.assertRaisesRegex(Blocked, "OUT_OF_SCOPE"):
                parse_plan(json.dumps(self.example), self.scope)

    def test_bad_json_extra_fields_overlap_and_mismatch(self):
        for text in (
            "{}",
            '{"summary":1,"summary":2}',
            "NaN",
            "not json",
            json.dumps({**self.example, "command": "do not execute"}),
            json.dumps({**self.example, "edits": [self.edit, self.edit]}),
        ):
            with self.subTest(text=text), self.assertRaises(Blocked):
                parse_plan(text, self.scope)
        for field, value in (
            ("start", True),
            ("end", 4),
            ("before", "wrong"),
            ("after", self.edit["before"]),
            ("after", "x\x00"),
            ("reason", []),
        ):
            item = {**self.edit, field: value}
            with self.subTest(field=field), self.assertRaises(Blocked):
                parse_plan(json.dumps({**self.example, "edits": [item]}), self.scope)

    def test_disposable_copies_no_execution_and_cleanup(self):
        scratch = self.base / "scratch"
        scratch.mkdir()
        self.edit["after"] = "    return quantity\nraise RuntimeError('never executed')"
        plan = parse_plan(json.dumps(self.example), self.scope)
        with (
            patch("tempfile.gettempdir", return_value=str(scratch)),
            patch("subprocess.Popen", side_effect=AssertionError),
        ):
            result = preview_patch(plan, self.scope, self.repo)
        self.assertIn("+raise RuntimeError", result["diff"])
        self.assertEqual(list(scratch.iterdir()), [])
        self.assertEqual((self.repo / "pricing.py").read_bytes(), self.original)

    def test_invalid_syntax_and_cleanup(self):
        self.edit["after"] = "    return ("
        plan = parse_plan(json.dumps(self.example), self.scope)
        with self.assertRaisesRegex(Blocked, "INVALID_SYNTAX"):
            preview_patch(plan, self.scope, self.repo)
        with (
            patch("tempfile.gettempdir", return_value=str(self.repo)),
            self.assertRaisesRegex(Blocked, "NO_SEPARATE"),
        ):
            preview_patch(plan, self.scope, self.repo)
        self.assertEqual((self.repo / "pricing.py").read_bytes(), self.original)

    def test_multiple_files_preserve_newlines_and_original_line_numbers(self):
        extra = self.repo / "more.py"
        extra.write_bytes(b"x = 1\r\ny = 2\r\n")
        _, scope = prepare(self.repo, "total", ["pricing.py", "more.py"])
        self.example["edits"].extend(
            [
                {
                    "path": "more.py",
                    "start": 1,
                    "end": 1,
                    "before": "x = 1",
                    "after": "x = 3\nz = 4",
                    "reason": "first",
                },
                {
                    "path": "more.py",
                    "start": 2,
                    "end": 2,
                    "before": "y = 2",
                    "after": "y = 5",
                    "reason": "second",
                },
            ]
        )
        plan = parse_plan(json.dumps(self.example), scope)
        result = preview_patch(plan, scope, self.repo)
        self.assertIn("+x = 3\r\n+z = 4\r\n+y = 5\r\n", result["diff"])
        self.assertEqual(extra.read_bytes(), b"x = 1\r\ny = 2\r\n")
        self.assertEqual(len(result["base_sha256"]), 2)
