"""Offline tests for the Phase 0 checks and delivery format."""

import io
import tempfile
import unittest
import zipfile
from pathlib import Path

from scripts import handoff as h


class HandoffTests(unittest.TestCase):
    def test_relative_link_and_case(self):
        h.check_markdown("docs/API.md", "[db](../Database.md)")
        for target in ("../database.md", "../../README.md", "../.env"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                h.check_markdown("docs/API.md", f"[bad]({target})")

    def test_code_is_not_a_link(self):
        h.check_markdown("README.md", "```text\n[example](absent)\n```")

    def test_invalid_examples(self):
        for text in ("```json\n{bad}\n```", "```text\nunfinished"):
            with self.assertRaises(ValueError):
                h.check_markdown("README.md", text)

    def test_defaults_cannot_be_overridden(self):
        template = (h.ROOT / ".env.example").read_text(encoding="utf-8")
        for change in ("GROQ_API_KEY=dummy", "PATCHWORK_OFFLINE=false"):
            with self.assertRaises(ValueError):
                h.check_env(template + "\n" + change)

    def test_bundle_is_reproducible_and_scoped(self):
        files = h.collect(h.ROOT)
        data = h.archive(files)
        self.assertEqual(data, h.archive(dict(reversed(list(files.items())))))
        with zipfile.ZipFile(io.BytesIO(data)) as bundle:
            self.assertEqual(bundle.namelist(), sorted(h.FILES))
            self.assertNotIn(".env", bundle.namelist())
            self.assertIsNone(bundle.testzip())

    def test_detect_corruption_and_substitution(self):
        files = {"README.md": b"expected"}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            h.build(folder, files)
            h.verify(folder, files)
            (folder / h.NAME).write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError, "checksum"):
                h.verify(folder, files)
            h.build(folder, {"README.md": b"substitution"})
            with self.assertRaisesRegex(ValueError, "checkout"):
                h.verify(folder, files)


if __name__ == "__main__":
    unittest.main()
