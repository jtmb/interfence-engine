"""Per-process GPU memory sampling in the screening runner; no GPU or model."""
from pathlib import Path
import subprocess
import sys
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import ihm_screen  # noqa: E402


def completed(stdout):
    return subprocess.CompletedProcess(args=[], returncode=0, stdout=stdout, stderr="")


class GpuProcessMemoryTests(unittest.TestCase):
    def test_parses_dedicated_and_shared_bytes(self):
        with unittest.mock.patch.object(ihm_screen.os, "name", "nt"), \
                unittest.mock.patch.object(ihm_screen.subprocess, "run",
                                           return_value=completed("5633015808 3225419776\n")) as run:
            self.assertEqual(ihm_screen.gpu_process_memory_mib(1234),
                             {"dedicated_mib": 5372, "shared_mib": 3076})
        script = run.call_args.args[0][-1]
        self.assertIn("pid_1234_*", script)

    def test_pid_is_forced_to_an_integer(self):
        with unittest.mock.patch.object(ihm_screen.os, "name", "nt"), \
                unittest.mock.patch.object(ihm_screen.subprocess, "run", return_value=completed("0 0")) as run:
            ihm_screen.gpu_process_memory_mib(42.9)
        self.assertIn("pid_42_*", run.call_args.args[0][-1])

    def test_fails_closed_to_none(self):
        with unittest.mock.patch.object(ihm_screen.os, "name", "nt"):
            with unittest.mock.patch.object(ihm_screen.subprocess, "run", return_value=completed("")):
                self.assertIsNone(ihm_screen.gpu_process_memory_mib(1))
            with unittest.mock.patch.object(ihm_screen.subprocess, "run", side_effect=OSError):
                self.assertIsNone(ihm_screen.gpu_process_memory_mib(1))
        self.assertIsNone(ihm_screen.gpu_process_memory_mib(None))

    def test_pelican_prompt_matches_the_frozen_harness(self):
        import pelican_decode
        text, limit, _ = ihm_screen.PROMPTS["pelican"]
        self.assertEqual(text, pelican_decode.PROMPT)
        self.assertEqual(limit, pelican_decode.FULL_TOKEN_LIMIT)


if __name__ == "__main__":
    unittest.main()
