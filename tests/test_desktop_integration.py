"""End-to-end tests for the desktop archive workflows.

These tests use real 7-Zip encryption and extraction in a temporary directory.
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from desktop.workers import OperationWorker


class DesktopArchiveWorkflowTests(unittest.TestCase):
    def test_create_verify_wrong_password_and_restore(self):
        with tempfile.TemporaryDirectory(prefix="obscura-desktop-test-") as temp:
            root = Path(temp)
            source = root / "source"
            output = root / "backup"
            restored = root / "restored"
            (source / "nested").mkdir(parents=True)
            (source / "hello.txt").write_text("Obscura integration test\n", encoding="utf-8")
            (source / "nested" / "data.bin").write_bytes(bytes(range(256)) * 8)
            password = "Correct-Horse-Battery-42!"

            creator = OperationWorker(
                "create",
                source=str(source),
                output=str(output),
                name="integration-test",
                compression=False,
                level=5,
                volume="none",
                password=password,
            )
            self.assertIn("Backup created", creator._create())

            verifier = OperationWorker("verify", folder=str(output), password=password)
            self.assertIn("verified successfully", verifier._verify(restore=False))

            wrong_password = OperationWorker("verify", folder=str(output), password="not-the-password")
            with self.assertRaisesRegex(RuntimeError, "Passphrase incorrect"):
                wrong_password._verify(restore=False)

            restorer = OperationWorker(
                "restore",
                folder=str(output),
                destination=str(restored),
                password=password,
            )
            self.assertIn("Restore completed", restorer._verify(restore=True))

            self.assertEqual(
                (restored / "source" / "hello.txt").read_text(encoding="utf-8"),
                "Obscura integration test\n",
            )
            self.assertEqual(
                (restored / "source" / "nested" / "data.bin").read_bytes(),
                bytes(range(256)) * 8,
            )


if __name__ == "__main__":
    unittest.main()
