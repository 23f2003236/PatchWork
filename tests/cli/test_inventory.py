"""Acceptance cases for bounded discovery and source analysis."""

import contextlib
import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from patchwork.analysis import parse_module
from patchwork.cli import main, render_text
from patchwork.inventory import InvalidRoot, Limits, scan


class InventoryTests(unittest.TestCase):
    def setUp(self):
        workspace = tempfile.TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        base = Path(workspace.name)
        self.repo = base / "repo"
        self.repo.mkdir()
        self.outside = base / "outside"
        self.outside.mkdir()
        (self.outside / "external.py").write_bytes(b"raise RuntimeError")

    def write(self, path, data=b"pass"):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return target

    def test_skip_exclusions_and_special_files(self):
        for name in (
            ".hidden",
            "venv",
            "build",
            "__pycache__",
            "node_modules",
            "site-packages",
            "dist",
        ):
            self.write(f"a/{name}/bad.py", b"\x00")
        self.write(".hidden.py", b"\x00")
        self.write("data.txt", b"\x00")
        if hasattr(os, "mkfifo"):
            os.mkfifo(self.repo / "pipe.py")
        self.write("visible.py")
        result = scan(self.repo)
        self.assertEqual([f["path"] for f in result.files], ["visible.py"])
        self.assertFalse(result.warnings)

    def assert_link_ignored(self, directory):
        with self.assertRaises(InvalidRoot):
            scan(directory)
        with patch.object(Path, "open", side_effect=AssertionError("outside read")):
            result = scan(self.repo)
        self.assertEqual(result.files, [])
        self.assertEqual(result.warnings, [])

    def test_symlink_file_and_directory(self):
        directory = self.repo / "alias"
        try:
            directory.symlink_to(self.outside, target_is_directory=True)
            (self.repo / "alias.py").symlink_to(self.outside / "external.py")
        except OSError as exc:
            if os.name == "nt" and exc.winerror == 1314:
                self.skipTest("Windows symlink privilege unavailable")
            raise
        self.assert_link_ignored(directory)

    @unittest.skipUnless(os.name == "nt", "Windows junctions only")
    def test_junction(self):
        import _winapi

        directory = self.repo / "linked"
        _winapi.CreateJunction(str(self.outside), str(directory))
        self.assertTrue(directory.is_junction())
        self.assert_link_ignored(directory)

    def test_size_boundary_and_overflow(self):
        self.write("allowed.py", b"#" * (512 * 1024))
        self.write("oversize.py", b"#" * (512 * 1024 + 1))
        result = scan(self.repo)
        self.assertEqual([f["path"] for f in result.files], ["allowed.py"])
        self.assertEqual(result.warnings, [{"path": "oversize.py", "code": "too_large"}])
        self.assertFalse(result.truncated)

    def test_lexical_cutoff_before_partial_file(self):
        self.write("a/child.py", b"class C: pass")
        self.write("b.py")
        self.write("a.py")
        for limits in (Limits(candidates=1), Limits(total_bytes=5)):
            result = scan(self.repo, limits)
            self.assertTrue(result.truncated)
            self.assertEqual([f["path"] for f in result.files], ["a.py"])
            self.assertEqual(result.warnings, [])
            self.assertIn("Partial inventory", render_text(result, [], False))

    def test_failed_parses_consume_budget(self):
        self.write("first.py", b"\x00")
        self.write("second.py")
        for limits in (Limits(total_bytes=1), Limits(candidates=1)):
            result = scan(self.repo, limits)
            self.assertTrue(result.truncated)
            self.assertFalse(result.files)
            self.assertEqual(result.warnings[0]["code"], "binary")

    def test_source_errors_and_encodings(self):
        self.write("nul.py", b"\x00binary")
        self.write("bad.py", b"# coding: unknown-charset\n")
        self.write("decode.py", b"# coding: utf-8\n#\xff")
        self.write("latin.py", b"# coding: latin-1\ndef caf\xe9(): pass\n")
        self.write("bom.py", b"\xef\xbb\xbfpass\n")
        result = scan(self.repo)
        self.assertEqual(result.files[1]["symbols"][0]["name"], "café")
        self.assertEqual(
            result.warnings,
            [
                {"path": "bad.py", "code": "decode_error"},
                {"path": "decode.py", "code": "decode_error"},
                {"path": "nul.py", "code": "binary"},
            ],
        )

    def test_permission_and_parse_limits(self):
        self.write("a.py")
        with patch.object(Path, "open", side_effect=PermissionError("sensitive")):
            self.assertEqual(scan(self.repo).warnings, [{"path": "a.py", "code": "io_error"}])
        with patch("patchwork.analysis.ast.parse", side_effect=RecursionError):
            self.assertEqual(scan(self.repo).warnings[0]["code"], "parse_limit")
        with patch("os.scandir", side_effect=PermissionError), self.assertRaises(InvalidRoot):
            scan(self.repo)

    def test_symbols_and_relative_imports(self):
        data = b"""import os, x.y as z
from ..app.auth import check
from . import local
import os
class Outer:
    class Inner:
        async def login(self):
            def nested(): pass
            return nested
    def sync(self): pass
async def go(): pass
"""
        file = parse_module("lib/auth.py", data)
        self.assertEqual(file["imports"], [".", "..app.auth", "os", "x.y"])
        self.assertEqual(
            [(s["name"], s["kind"], s["start"], s["end"]) for s in file["symbols"]],
            [
                ("Outer", "class", 5, 10),
                ("Outer.Inner", "class", 6, 9),
                ("Outer.Inner.login", "async_method", 7, 9),
                ("Outer.Inner.login.nested", "function", 8, 8),
                ("Outer.sync", "method", 10, 10),
                ("go", "async_function", 11, 11),
            ],
        )

    def test_classification(self):
        for path in ("a/tests/case.py", "test_ok.py", "a/unit_test.py"):
            self.assertTrue(parse_module(path, b"")["is_test"])
        for path in ("test.py", "testing.py", "mytests/case.py"):
            self.assertFalse(parse_module(path, b"")["is_test"])

    def test_network_and_process_creation_disabled(self):
        self.write("sample.py", b"import socket\nimport subprocess\n")
        with (
            patch("socket.socket", side_effect=AssertionError),
            patch("subprocess.Popen", side_effect=AssertionError),
        ):
            self.assertEqual(scan(self.repo).files[0]["imports"], ["socket", "subprocess"])

    def test_internal_error_is_sanitized(self):
        error = io.StringIO()
        with (
            patch("patchwork.cli.scan", side_effect=RuntimeError("private")),
            contextlib.redirect_stderr(error),
        ):
            self.assertEqual(main(["inspect", "--repo", str(self.repo)]), 1)
        self.assertNotIn("private", error.getvalue())
        self.assertIn("error", error.getvalue())
