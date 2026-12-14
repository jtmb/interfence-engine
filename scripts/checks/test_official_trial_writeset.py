"""Synthetic tests for the offline selective write-set capture/restore tool.

All fixtures are temporary directories; no engine, installed runtime, repository
file or real trial state is read, launched or modified.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "scripts" / "runtime"))
import official_trial_writeset as writeset  # noqa: E402


def run(args: list[str]):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        code = writeset.main(args)
    return code, json.loads(stream.getvalue())


class Fixture:
    def __init__(self, base: Path):
        self.base = base
        self.allowed = base / "allowed"
        self.allowed.mkdir()
        self.backup = base / "backup"
        self.backup.mkdir()
        self.receipt = base / "receipt.json"

    def capture(self, targets=(), logs=(), receipt=None, backup=None):
        args = [
            "capture",
            "--allowed-root",
            str(self.allowed),
            "--backup-root",
            str(backup or self.backup),
            "--receipt",
            str(receipt or self.receipt),
        ]
        for target in targets:
            args += ["--target", str(target)]
        for log in logs:
            args += ["--log", str(log)]
        return run(args)

    def restore(self, receipt=None, backup=None, allowed=None):
        return run(
            [
                "restore",
                "--receipt",
                str(receipt or self.receipt),
                "--allowed-root",
                str(allowed or self.allowed),
                "--backup-root",
                str(backup or self.backup),
            ]
        )


class WritesetTests(unittest.TestCase):
    def test_capture_and_restore_existing_and_absent_files(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            launcher = fixture.allowed / "run-qwen4.bat"
            config = fixture.allowed / "config.json"
            absent = fixture.allowed / "created-after-start.pid"
            launcher.write_bytes(b"@echo off\r\nlauncher\r\n")
            config.write_bytes(b'{"port": 8083}\n')
            code, report = fixture.capture(targets=[launcher, config, absent])
            self.assertEqual(code, 0, report)
            self.assertEqual(report["status"], "captured")
            self.assertFalse(report["log_content_read"])
            rows = {Path(row["path"]).name: row for row in report["targets"]}
            self.assertEqual(rows["run-qwen4.bat"]["prior_state"], "present")
            self.assertEqual(
                rows["run-qwen4.bat"]["sha256"], writeset._sha256_file(launcher)[0]
            )
            self.assertEqual(rows["created-after-start.pid"]["prior_state"], "absent")
            backup_path = fixture.backup / rows["run-qwen4.bat"]["backup"]["name"]
            self.assertTrue(backup_path.is_file())
            self.assertEqual(backup_path.read_bytes(), b"@echo off\r\nlauncher\r\n")

            launcher.write_bytes(b"changed during trial")
            config.unlink()
            absent.write_bytes(b"pid-1234\n")
            code, report = fixture.restore()
            self.assertEqual(code, 0, report)
            self.assertEqual(report["status"], "restored")
            self.assertEqual(launcher.read_bytes(), b"@echo off\r\nlauncher\r\n")
            self.assertEqual(config.read_bytes(), b'{"port": 8083}\n')
            self.assertFalse(absent.exists())
            statuses = {
                Path(row["path"]).name: row["status"] for row in report["targets"]
            }
            self.assertEqual(statuses["run-qwen4.bat"], "restored")
            self.assertEqual(statuses["config.json"], "restored")
            self.assertEqual(
                statuses["created-after-start.pid"], "removed_created_path"
            )

    def test_log_is_metadata_only_and_never_modified(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            log = fixture.allowed / "official.log"
            log.write_bytes(b"line-one\n")
            code, report = fixture.capture(logs=[log])
            self.assertEqual(code, 0, report)
            row = report["targets"][0]
            self.assertEqual(row["role"], "log")
            self.assertEqual(row["prior_state"], "present")
            self.assertEqual(row["size"], 9)
            self.assertIsNone(row["sha256"])
            self.assertIsNone(row["backup"])
            self.assertFalse(report["log_content_read"])
            log.write_bytes(b"line-one\nline-two\n")
            code, report = fixture.restore()
            self.assertEqual(code, 0, report)
            self.assertEqual(log.read_bytes(), b"line-one\nline-two\n")
            restored = report["targets"][0]
            self.assertEqual(restored["status"], "log_untouched")
            self.assertEqual(restored["prior_size"], 9)
            self.assertEqual(restored["current_size"], 18)
            self.assertFalse(restored["content_read"])

    def test_shrunk_log_refuses_before_any_file_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            config = fixture.allowed / "config.json"
            log = fixture.allowed / "official.log"
            config.write_bytes(b"original")
            log.write_bytes(b"12345")
            code, report = fixture.capture(targets=[config], logs=[log])
            self.assertEqual(code, 0, report)
            config.write_bytes(b"changed")
            log.write_bytes(b"12")
            code, report = fixture.restore()
            self.assertEqual(code, 2, report)
            self.assertIn("log target shrank", report["reason"])
            self.assertEqual(config.read_bytes(), b"changed")
            self.assertEqual(log.read_bytes(), b"12")

    def test_refuses_credential_like_names_before_any_write(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            for name in (
                "api_key.txt",
                "token.json",
                "secret.env",
                "auth/credentials.json",
            ):
                target = fixture.allowed / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(b"credential-bytes")
                receipt = fixture.base / f"receipt-{name.replace('/', '-')}.json"
                code, report = fixture.capture(targets=[target], receipt=receipt)
                self.assertEqual(code, 2, (name, report))
                self.assertIn("credential", report["reason"])
                self.assertFalse(receipt.exists())
                self.assertEqual(list(fixture.backup.iterdir()), [])
                self.assertEqual(target.read_bytes(), b"credential-bytes")
            tokenizer = fixture.allowed / "tokenizer.json"
            tokenizer.write_bytes(b"tokenizer-bytes")
            receipt = fixture.base / "receipt-tokenizer.json"
            code, report = fixture.capture(targets=[tokenizer], receipt=receipt)
            self.assertEqual(code, 0, report)

    def test_refuses_outside_relative_duplicate_directory_and_bad_roots(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            fixture = Fixture(base)
            inside = fixture.allowed / "file.txt"
            inside.write_bytes(b"x")
            outside = base / "outside.txt"
            outside.write_bytes(b"y")
            code, report = fixture.capture(targets=[outside])
            self.assertEqual(code, 2)
            self.assertIn("outside the allowed root", report["reason"])
            code, report = fixture.capture(targets=["relative.txt"])
            self.assertEqual(code, 2)
            self.assertIn("absolute", report["reason"])
            code, report = fixture.capture(targets=[inside, inside])
            self.assertEqual(code, 2)
            self.assertIn("duplicate", report["reason"])
            directory = fixture.allowed / "made-dir"
            directory.mkdir()
            code, report = fixture.capture(targets=[directory])
            self.assertEqual(code, 2)
            self.assertIn("directory", report["reason"])
            missing_parent = fixture.allowed / "no-such-parent" / "file.txt"
            code, report = fixture.capture(targets=[missing_parent])
            self.assertEqual(code, 2)
            self.assertIn("missing ancestor", report["reason"])
            code, report = fixture.capture(tuple(), tuple())
            self.assertEqual(code, 2)
            self.assertIn("at least one", report["reason"])
            code, report = fixture.capture(
                targets=[inside], backup=fixture.allowed / "backup-inside"
            )
            self.assertEqual(code, 2)
            self.assertIn("backup root", report["reason"])
            repo_docs = REPO_ROOT / "docs"
            code, report = fixture.capture(targets=[inside], backup=repo_docs)
            self.assertEqual(code, 2)
            self.assertIn("outside the repository", report["reason"])
            missing_allowed = base / "missing-allowed"
            result = run(
                [
                    "capture",
                    "--allowed-root",
                    str(missing_allowed),
                    "--backup-root",
                    str(fixture.backup),
                    "--target",
                    str(inside),
                    "--receipt",
                    str(fixture.receipt),
                ]
            )
            self.assertEqual(result[0], 2)
            self.assertFalse(fixture.receipt.exists())

    def test_refuses_existing_receipt_without_overwrite(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            target = fixture.allowed / "file.txt"
            target.write_bytes(b"x")
            fixture.receipt.write_text("keep\n", encoding="utf-8")
            code, report = fixture.capture(targets=[target])
            self.assertEqual(code, 2)
            self.assertIn("already exists", report["reason"])
            self.assertEqual(fixture.receipt.read_text(encoding="utf-8"), "keep\n")
            self.assertEqual(list(fixture.backup.iterdir()), [])

    def test_preflight_refuses_tampered_backup_without_partial_restore(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            first = fixture.allowed / "a.txt"
            second = fixture.allowed / "b.txt"
            first.write_bytes(b"first-original")
            second.write_bytes(b"second-original")
            code, report = fixture.capture(targets=[first, second])
            self.assertEqual(code, 0, report)
            first.write_bytes(b"first-trial")
            second.write_bytes(b"second-trial")
            rows = {Path(row["path"]).name: row for row in report["targets"]}
            tampered = fixture.backup / rows["b.txt"]["backup"]["name"]
            tampered.write_bytes(b"not-the-backup")
            code, report = fixture.restore()
            self.assertEqual(code, 2, report)
            self.assertIn("does not match", report["reason"])
            self.assertEqual(first.read_bytes(), b"first-trial")
            self.assertEqual(second.read_bytes(), b"second-trial")

    def test_restore_root_mismatch_and_malformed_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            target = fixture.allowed / "a.txt"
            target.write_bytes(b"original")
            code, report = fixture.capture(targets=[target])
            self.assertEqual(code, 0, report)
            other_backup = fixture.base / "other-backup"
            other_backup.mkdir()
            code, report = fixture.restore(backup=other_backup)
            self.assertEqual(code, 2)
            self.assertIn("backup root", report["reason"])
            other_allowed = fixture.base / "other-allowed"
            other_allowed.mkdir()
            code, report = fixture.restore(allowed=other_allowed)
            self.assertEqual(code, 2)
            self.assertIn("allowed root", report["reason"])
            code, report = fixture.restore(receipt=fixture.base / "missing.json")
            self.assertEqual(code, 2)
            self.assertIn("plain regular file", report["reason"])
            malformed = fixture.base / "malformed.json"
            malformed.write_text("{not-json", encoding="utf-8")
            code, report = fixture.restore(receipt=malformed)
            self.assertEqual(code, 1)
            self.assertEqual(report["status"], "unresolved")

    def test_refuses_absent_target_replaced_by_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            absent = fixture.allowed / "created.pid"
            code, report = fixture.capture(targets=[absent])
            self.assertEqual(code, 0, report)
            absent.mkdir()
            code, report = fixture.restore()
            self.assertEqual(code, 2, report)
            self.assertIn("directory", report["reason"])
            self.assertTrue(absent.is_dir())

    def test_refuses_symlink_or_reparse_target(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            real = fixture.allowed / "real.txt"
            real.write_bytes(b"real")
            link = fixture.allowed / "link.txt"
            try:
                link.symlink_to(real)
            except (OSError, NotImplementedError):
                if os.name != "nt":
                    self.skipTest("symlink creation is unavailable on this host")
                real_dir = fixture.allowed / "real-dir"
                real_dir.mkdir()
                link = fixture.allowed / "junction"
                completed = subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(link), str(real_dir)],
                    capture_output=True,
                    text=True,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                if completed.returncode != 0:
                    self.skipTest("neither symlink nor junction creation is available")
            code, report = fixture.capture(targets=[link])
            self.assertEqual(code, 2, report)
            self.assertIn("link or reparse", report["reason"].lower())

    def test_restore_recovers_absent_file_left_absent(self):
        with tempfile.TemporaryDirectory() as temp:
            fixture = Fixture(Path(temp))
            absent = fixture.allowed / "never-created.pid"
            code, report = fixture.capture(targets=[absent])
            self.assertEqual(code, 0, report)
            code, report = fixture.restore()
            self.assertEqual(code, 0, report)
            self.assertEqual(report["targets"][0]["status"], "absent")
            self.assertFalse(absent.exists())


if __name__ == "__main__":
    unittest.main()
