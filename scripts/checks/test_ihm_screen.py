"""IHM screening runner guards; no model, GPU or network."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benchmarks'))
import ihm_screen  # noqa: E402


class RecallPromptTests(unittest.TestCase):
    def test_needle_once_near_seventy_percent_depth(self):
        text = ihm_screen.recall_prompt(3000)
        self.assertEqual(text.count(ihm_screen.NEEDLE), 1)
        body = text.split('\n\n', 1)[1]
        depth = body.index(ihm_screen.NEEDLE) / len(body)
        self.assertTrue(0.6 < depth < 0.8, depth)
        self.assertEqual(text, ihm_screen.recall_prompt(3000))  # frozen bytes


class WatchdogTests(unittest.TestCase):
    def test_kills_server_when_available_ram_is_below_floor(self):
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
        try:
            dog = ihm_screen.Watchdog(child, floor_bytes=2**62)  # any real host is below this floor
            dog.start()
            dog.join(10)
            self.assertIsNotNone(dog.tripped)
            self.assertIsNotNone(child.wait(10))
            self.assertIn('large_private_holders_mib', dog.tripped)
        finally:
            if child.poll() is None:
                child.kill()

    def test_stop_reasons_ram_commit_and_controller_backend(self):
        cases = [dict(floor_bytes=2**62, expect='ram_floor'),
                 dict(floor_bytes=1, commit_floor_bytes=2**62, expect='commit_floor')]
        for case in cases:
            expect = case.pop('expect')
            child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
            try:
                dog = ihm_screen.Watchdog(child, **case)
                dog.start()
                dog.join(10)
                self.assertEqual(dog.tripped['reason'], expect)
                self.assertIsNotNone(child.wait(10))
            finally:
                if child.poll() is None:
                    child.kill()
        with socket.socket() as backend:
            backend.bind(('127.0.0.1', 0))
            backend.listen(1)
            child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
            try:
                with unittest.mock.patch.object(ihm_screen, 'CONTROLLER_BACKEND_PORT', backend.getsockname()[1]):
                    dog = ihm_screen.Watchdog(child, floor_bytes=1)
                    dog.start()
                    dog.join(10)
                self.assertEqual(dog.tripped['reason'], 'controller_backend_started')
            finally:
                if child.poll() is None:
                    child.kill()

    def test_records_timeline_without_tripping_above_floor(self):
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(3)'])
        dog = ihm_screen.Watchdog(child, floor_bytes=1)
        dog.start()
        dog.join(15)
        self.assertIsNone(dog.tripped)
        self.assertGreaterEqual(len(dog.timeline), 1)
        self.assertEqual(len(dog.timeline[0]), 4)


class ResidencyTests(unittest.TestCase):
    POLICY = {'ram_stop_bytes': 200_000_000, 'commit_stop_bytes': 200_000_000,
              'pressure_headroom_margin_bytes': 200_000_000, 'pressure_settle_seconds': 2.0,
              'physical_residency_headroom_bytes': 2**30, 'physical_residency_minimum_working_set_bytes': 2**30}

    @unittest.skipUnless(os.name == 'nt', 'Windows working-set control')
    def test_attaches_saved_policy_control_and_reports_state(self):
        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(3)'])
        try:
            dog = ihm_screen.Watchdog(child, floor_bytes=1, residency_policy=self.POLICY)
            dog.start()
            dog.join(15)
            self.assertIsNone(dog.tripped)
            snap = dog.residency.snapshot()
            self.assertEqual(snap['adapter'], 'windows-pageable-working-set-v1')
            self.assertIn(snap['state'], ('bounded', 'os_default'))
            self.assertEqual(snap['target_free_ram_bytes'], 2**30)
        finally:
            if child.poll() is None:
                child.kill()
            dog.residency.close()


class AdmissionTests(unittest.TestCase):
    def test_refuses_when_the_screening_port_is_listening(self):
        with socket.socket() as server, tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as root:
            server.bind(('127.0.0.1', 0))
            server.listen(1)
            port = server.getsockname()[1]
            old = os.environ.get('INTERFENCE_ARTIFACT_ROOT')
            os.environ['INTERFENCE_ARTIFACT_ROOT'] = root
            try:
                with self.assertRaises(SystemExit) as caught:
                    ihm_screen.main(['--name', 'refusal', '--exe', 'missing.exe', '--model', 'missing.gguf',
                                     '--port', str(port)])
                self.assertIn('already listening', str(caught.exception))
            finally:
                if old is None:
                    os.environ.pop('INTERFENCE_ARTIFACT_ROOT')
                else:
                    os.environ['INTERFENCE_ARTIFACT_ROOT'] = old

    SAVED = {'ram_stop_bytes': 200_000_000, 'commit_stop_bytes': 200_000_000}

    def test_refuses_a_floor_below_the_saved_ram_stop(self):
        with unittest.mock.patch.object(ihm_screen, 'saved_residency_policy', return_value=dict(self.SAVED)):
            with self.assertRaises(SystemExit) as caught:
                ihm_screen.main(['--name', 'refusal', '--exe', 'missing.exe', '--model', 'missing.gguf',
                                 '--floor-ram-mib', '1'])
        self.assertIn('never weakened', str(caught.exception))

    def test_refuses_the_controller_backend_port(self):
        with self.assertRaises(SystemExit) as caught:
            ihm_screen.main(['--name', 'refusal', '--exe', 'missing.exe', '--model', 'missing.gguf',
                             '--port', str(ihm_screen.CONTROLLER_BACKEND_PORT)])
        self.assertIn('private backend port', str(caught.exception))

    def test_refuses_when_commit_headroom_is_below_the_saved_stop(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as root:
            old = os.environ.get('INTERFENCE_ARTIFACT_ROOT')
            os.environ['INTERFENCE_ARTIFACT_ROOT'] = root
            try:
                saved = dict(self.SAVED, commit_stop_bytes=2**62)
                with unittest.mock.patch.object(ihm_screen, 'saved_residency_policy', return_value=saved), \
                        unittest.mock.patch.object(ihm_screen, 'listening', return_value=False):
                    with self.assertRaises(SystemExit) as caught:
                        ihm_screen.main(['--name', 'refusal', '--exe', 'missing.exe', '--model', 'missing.gguf',
                                         '--port', '1'])
                self.assertIn('commit headroom', str(caught.exception))
            finally:
                if old is None:
                    os.environ.pop('INTERFENCE_ARTIFACT_ROOT')
                else:
                    os.environ['INTERFENCE_ARTIFACT_ROOT'] = old

    def test_refuses_below_admission_ram(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as root:
            old = os.environ.get('INTERFENCE_ARTIFACT_ROOT')
            os.environ['INTERFENCE_ARTIFACT_ROOT'] = root
            try:
                with self.assertRaises(SystemExit) as caught:
                    ihm_screen.main(['--name', 'refusal', '--exe', 'missing.exe', '--model', 'missing.gguf',
                                     '--port', '1', '--admit-ram-mib', str(2**30)])
                self.assertIn('below admission', str(caught.exception))
            finally:
                if old is None:
                    os.environ.pop('INTERFENCE_ARTIFACT_ROOT')
                else:
                    os.environ['INTERFENCE_ARTIFACT_ROOT'] = old


if __name__ == '__main__':
    unittest.main()
