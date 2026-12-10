"""Prove an admission record blocks only while it is unretired or its process lives."""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import psutil

sys.path[:0] = [
    str(Path(__file__).resolve().parent),
    str(Path(__file__).resolve().parents[1] / "runtime"),
]
import verify_host_ram_candidate as candidate


def dead_pid():
    pid = 0x7FFFFFF0
    while psutil.pid_exists(pid):
        pid -= 4
    return pid


def live_identity():
    process = psutil.Process(os.getpid())
    return {"pid": process.pid, "created": process.create_time(), "exe": process.exe()}


class LiveAdmissionTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def marker(self, record):
        path = Path(self.folder.name) / "qwen-managed-admission.json"
        path.write_text(
            record if isinstance(record, str) else json.dumps(record),
            encoding="utf-8",
        )
        return path

    def test_retired_record_with_dead_pid_does_not_block(self):
        path = self.marker(
            {
                "state": "stopped_requires_review",
                "retired": True,
                "process": {"pid": dead_pid(), "created": 1.0, "exe": "x.exe"},
            }
        )
        self.assertIsNone(candidate.live_admission(path, psutil))

    def test_live_matching_pid_blocks_even_when_retired(self):
        path = self.marker({"retired": True, "process": live_identity()})
        self.assertEqual(
            candidate.live_admission(path, psutil),
            "Live guard admission process: qwen-managed-admission.json",
        )

    def test_unretired_record_blocks_even_with_dead_pid(self):
        path = self.marker(
            {"state": "admitted", "process": {"pid": dead_pid(), "created": 1.0}}
        )
        self.assertEqual(
            candidate.live_admission(path, psutil),
            "Unretired guard admission record: qwen-managed-admission.json",
        )

    def test_reused_pid_with_another_creation_time_does_not_block(self):
        identity = live_identity()
        identity["created"] += 1.0
        path = self.marker({"retired": True, "process": identity})
        self.assertIsNone(candidate.live_admission(path, psutil))

    def test_malformed_or_incomplete_records_stay_blocked(self):
        cases = (
            "{not json",
            {},
            {"retired": True},
            {"retired": True, "process": {"pid": 0, "created": 1.0}},
            {"retired": True, "process": {"pid": 4, "created": "now"}},
        )
        for record in cases:
            with self.subTest(record=record):
                path = self.marker(record)
                self.assertIsNotNone(candidate.live_admission(path, psutil))


class RetryReceiptTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)
        (self.root / "checks").mkdir()
        self.base = self.root / "checks" / candidate.OUTPUT

    def test_consumed_retry_refuses_regardless_of_receipt_presence(self):
        retry = self.base.with_name(candidate.LOADER_RETRY_OUTPUT)
        for original_exists, retry_exists in (
            (False, False),
            (True, False),
            (False, True),
            (True, True),
        ):
            with self.subTest(original=original_exists, retry=retry_exists):
                for path, exists in (
                    (self.base, original_exists),
                    (retry, retry_exists),
                ):
                    if exists:
                        path.write_text("fixture\n", encoding="utf-8")
                    else:
                        path.unlink(missing_ok=True)
                # Stand in for an exact original without relying on private evidence.
                with patch.object(
                    candidate, "digest", return_value=candidate.LOADER_FAILURE_SHA256
                ):
                    with self.assertRaisesRegex(RuntimeError, "already consumed"):
                        candidate.retry_receipt(self.root)

    def test_unconsumed_gate_rejects_a_different_original(self):
        self.base.write_text('{"state":"passed_synthetic_only"}\n', encoding="utf-8")
        with patch.object(candidate, "LOADER_RETRY_CONSUMED", False):
            with self.assertRaisesRegex(RuntimeError, "does not match its pin"):
                candidate.retry_receipt(self.root)

    def test_both_execution_modes_refuse_before_opening_the_artifact_root(self):
        for extra in ([], ["--retry"]):
            with self.subTest(retry=bool(extra)):
                with patch.object(
                    sys, "argv", ["verifier", "--execute", "--luid", "0", "1", *extra]
                ):
                    with patch.object(
                        candidate,
                        "owned_root",
                        side_effect=AssertionError("artifact access"),
                    ):
                        with self.assertRaisesRegex(RuntimeError, "already consumed"):
                            candidate.main()


if __name__ == "__main__":
    unittest.main()
