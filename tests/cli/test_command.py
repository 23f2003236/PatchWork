"""Exercise the installed command outside the source tree."""

import hashlib
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEMO = ROOT / "examples" / "login"


class CommandTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)
        self.command = shutil.which("patchwork")
        self.assertIsNotNone(self.command, "Install PATCHWORK before running CLI tests")

    def cli(self, *args, code=0):
        result = subprocess.run(
            [self.command, "inspect", *args],
            check=False,
            capture_output=True,
            cwd=self.repo.parent,
            timeout=15,
        )
        self.assertEqual(result.returncode, code, result.stderr)
        if code:
            self.assertEqual(result.stdout, b"")
            self.assertIn(b"error", result.stderr)
            self.assertNotIn(b"Traceback", result.stderr)
        else:
            self.assertEqual(result.stderr, b"")
        return result.stdout

    def test_help(self):
        help_text = self.cli("--help")
        for option in ("--repo", "--query", "--top-k", "--json"):
            self.assertIn(option.encode(), help_text)

    def test_invalid_arguments(self):
        self.cli(code=2)
        self.cli("--repo", self.repo / "missing", code=2)
        self.cli("--repo", ROOT / "README.md", code=2)
        for args in (
            ("--query", ""),
            ("--query", "?!"),
            ("--top-k", "0"),
            ("--top-k", "101"),
            ("--top-k", "2.5"),
        ):
            with self.subTest(args=args):
                self.cli("--repo", self.repo, *args, "--json", code=2)

    def test_golden_report_and_k(self):
        spec = (ROOT / "docs/Phase1.md").read_text(encoding="utf-8")
        expected = json.loads(spec.split("```json\n", 1)[1].split("```", 1)[0])
        output = self.cli("--repo", DEMO, "--query", "login auth", "--top-k", "2", "--json")
        self.assertEqual(json.loads(output), expected)
        self.assertTrue(output.endswith(b"\n"))
        self.assertEqual(output.count(b"\n"), 1)
        ranked = self.cli(
            "--repo", DEMO, "--query", "LOGIN_auth Login", "--top-k", "1", "--json"
        )
        expected["matches"] = expected["matches"][:1]
        self.assertEqual(json.loads(ranked), expected)

    def test_inventory_empty_and_partial(self):
        empty = json.loads(self.cli("--repo", self.repo, "--json"))
        self.assertEqual(
            empty,
            {
                "schema_version": 1,
                "files": [],
                "warnings": [],
                "matches": [],
                "truncated": False,
            },
        )
        (self.repo / "bad.py").write_bytes(b"def private_marker(:")
        (self.repo / "good.py").write_bytes(b"def ok(): pass")
        output = self.cli("--repo", self.repo, "--json")
        self.assertNotIn(b"private_marker", output)
        self.assertNotIn(str(self.repo).encode(), output)
        report = json.loads(output)
        self.assertEqual(report["warnings"], [{"path": "bad.py", "code": "syntax_error"}])
        self.assertEqual(report["files"][0]["path"], "good.py")
        self.assertEqual(report["matches"], [])
        text = self.cli("--repo", self.repo)
        self.assertIn(b"bad.py  (syntax_error)", text)
        self.assertIn(b"good.py", text)

    def test_ties_and_stability_across_roots(self):
        for number in reversed(range(12)):
            (self.repo / f"item_{number}.py").write_bytes(b"def item_item(): pass")
        other = self.enterContext(tempfile.TemporaryDirectory())
        shutil.copytree(self.repo, other, dirs_exist_ok=True)
        args = ("--query", "item", "--json")
        original = self.cli("--repo", self.repo, *args)
        self.assertEqual(original, self.cli("--repo", other, *args))
        result = json.loads(original)
        self.assertEqual(len(result["files"]), 12)
        self.assertEqual(
            [m["path"] for m in result["matches"]],
            sorted(f"item_{i}.py" for i in range(12))[:10],
        )
        self.assertEqual({m["score"] for m in result["matches"]}, {6})

    def test_unchanged_tree_and_no_imports(self):
        def snapshot():
            return {
                p.relative_to(self.repo): hashlib.sha256(p.read_bytes()).digest()
                if p.is_file()
                else None
                for p in self.repo.rglob("*")
            }

        (self.repo / ".env").write_bytes(b"EXAMPLE=private_marker")
        (self.repo / "unsafe.py").write_bytes(
            b"from pathlib import Path\nPath(__file__).with_name('sentinel').touch()\n"
            b"private_marker = 'must never occur in output'\n"
        )
        before = snapshot()
        output = self.cli("--repo", self.repo, "--query", "private_marker", "--json")
        self.assertEqual(before, snapshot())
        self.assertNotIn(b"private_marker", output)
        self.assertEqual(json.loads(output)["matches"], [])

    def test_text_match_explanation(self):
        output = self.cli("--repo", DEMO, "--query", "login auth")
        self.assertIn(
            b"7  tests/test_login.py  (import:auth, path:login, symbol:login)", output
        )
        self.assertIn(b"6  app/auth.py  (path:auth, symbol:login)", output)
