"""Restore-tool contracts; no model load, no network."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1]
RUNTIME = SCRIPTS / "runtime"
RESTORE = RUNTIME / "restore_strata.py"
SNAPSHOT = RUNTIME / "snapshot_deployment.py"
DEPLOY = SCRIPTS.parent / "deploy"


class RestoreContractTests(unittest.TestCase):
    def test_incremental_refresh_preserves_unreferenced_profiles_and_refuses_dirty_inputs(self):
        sys.path.insert(0,str(RUNTIME))
        import snapshot_deployment as snapshot
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as temporary:
            root=Path(temporary);live=root/'live';deploy=root/'deploy'
            (live/snapshot.RUNTIME_DIR).mkdir(parents=True);(live/'profiles').mkdir()
            (live/'models.json').write_text('{"models":{}}')
            (live/'profiles/current.json').write_text('{"current":true}')
            (deploy/'profiles').mkdir(parents=True);sentinel=deploy/'profiles/unique-source.json'
            sentinel.write_text('{"unique":true}')
            manifest=deploy/'manifest.json';manifest.write_text('{"files":{}}')
            with patch.object(snapshot,'DEPLOY',deploy),patch.object(snapshot,'MANIFEST',manifest):
                snapshot.snapshot(live)
                self.assertEqual(sentinel.read_text(),'{"unique":true}')
                manifest.write_text(json.dumps({'files':{'profiles/current.json':snapshot.digest(deploy/'profiles/current.json')}}))
                (deploy/'profiles/current.json').write_text('{"user_edit":true}')
                with self.assertRaisesRegex(SystemExit,'Preserve edited'):snapshot.snapshot(live)
                self.assertEqual((deploy/'profiles/current.json').read_text(),'{"user_edit":true}')

    def test_unregistered_profile_collision_refuses_before_any_runtime_copy(self):
        sys.path.insert(0,str(RUNTIME))
        import snapshot_deployment as snapshot
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as temporary:
            root=Path(temporary);live=root/'live';deploy=root/'deploy'
            (live/snapshot.RUNTIME_DIR).mkdir(parents=True);(live/'profiles').mkdir()
            (live/snapshot.RUNTIME_DIR/'module.py').write_text('new_runtime = True\n')
            (live/'models.json').write_text('{"models":{}}')
            (live/'profiles/collision.json').write_text('{"live":true}')
            (deploy/'profiles').mkdir(parents=True)
            collision=deploy/'profiles/collision.json';collision.write_text('{"unique_source":true}')
            manifest=deploy/'manifest.json';manifest.write_text('{"files":{}}')
            with patch.object(snapshot,'DEPLOY',deploy),patch.object(snapshot,'MANIFEST',manifest):
                with self.assertRaisesRegex(SystemExit,'Preserve unregistered'):snapshot.snapshot(live)
            self.assertFalse((deploy/snapshot.RUNTIME_DIR/'module.py').exists())
            self.assertEqual(collision.read_text(),'{"unique_source":true}')

    def test_manifest_pins_the_tracked_deployment(self):
        manifest = json.loads((DEPLOY / "manifest.json").read_text())
        self.assertEqual(manifest["schema"], 1)
        self.assertIn(manifest["runtime_directory"] + "/model_controller.py", manifest["files"])
        self.assertIn("profiles/cybertiel35b-q4xl-mtp-cpuvision-cache-none-v1.json", manifest["files"])
        self.assertIn("launch/strata-coder-uncensored-latest.json", manifest["files"])
        self.assertNotIn("models.json.before-cache-enable-20261112", manifest["files"])
        self.assertGreaterEqual(len(manifest["files"]), 55)
        engine = json.loads((DEPLOY / "engine-source.json").read_text())
        self.assertEqual(engine["schema"], 2)
        self.assertEqual(set(engine["trees"]), {"runtime", "workspace"})
        self.assertEqual(engine["trees"]["runtime"]["path"], "native/llama.cpp")
        self.assertEqual(engine["trees"]["workspace"]["path"], "native/workspace")

    def test_restore_recreates_and_verifies_a_clean_root(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as temporary:
            target = Path(temporary) / "strata"
            result = subprocess.run(
                [sys.executable, "-B", str(RESTORE), "--target", str(target), "--json"],
                capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            pinned = json.loads((DEPLOY / "runtime/controller-source.json").read_text())
            self.assertEqual(report["control_layer"]["runtime_modules"], len(pinned["files"]))
            self.assertEqual(report["control_layer"]["descriptor_owner"],
                             "CyberTiel managed OpenCode integration")
            descriptor = json.loads((target / "runtime/controller-source.json").read_text())
            manifest = json.loads((DEPLOY / "manifest.json").read_text())
            self.assertEqual(Path(descriptor["directory"]), target / manifest["runtime_directory"])
            catalog = json.loads((target / "models.json").read_text())
            for entry in catalog["models"].values():
                profile = Path(entry["profile"])
                self.assertTrue(profile.is_file(), profile)
            # Weights stay outside the restored root.
            self.assertEqual(Path(catalog["model_library_root"]), Path(r"F:\Strata-data\models"))
            for entry in catalog["models"].values():
                self.assertTrue(Path(entry["profile"]).is_absolute())
            # A second pass must verify without rewriting.
            verified = subprocess.run(
                [sys.executable, "-B", str(RESTORE), "--target", str(target),
                 "--verify-only", "--json"], capture_output=True, text=True, timeout=60)
            self.assertEqual(verified.returncode, 0, verified.stderr)

    def test_restore_refuses_a_non_empty_target_without_consent(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as temporary:
            target = Path(temporary)
            (target / "models.json").write_text("{}")
            result = subprocess.run(
                [sys.executable, "-B", str(RESTORE), "--target", str(target)],
                capture_output=True, text=True, timeout=60)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("not empty", result.stderr)

    def test_snapshot_check_reports_drift_without_rewriting_manifest(self):
        with tempfile.TemporaryDirectory(
            dir=os.environ.get("STRATA_TEST_TMP")
        ) as temporary:
            root = Path(temporary)
            script = root / "scripts/runtime/snapshot_deployment.py"
            script.parent.mkdir(parents=True)
            shutil.copyfile(SNAPSHOT, script)
            deploy = root / "deploy"
            deploy.mkdir()
            live = root / "live"
            runtime = json.loads((DEPLOY / "manifest.json").read_text())[
                "runtime_directory"
            ]
            (live / runtime).mkdir(parents=True)
            (live / "models.json").write_text("{}")
            (root / "native/llama.cpp").mkdir(parents=True)

            command = [sys.executable, "-B", str(script), "--live", str(live)]
            result = subprocess.run(
                command + ["--write", "--json"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            manifest = deploy / "manifest.json"
            engine = deploy / "engine-source.json"
            report_files = (manifest, engine)

            def stamps():
                return [
                    (path.read_bytes(), path.stat().st_mtime_ns)
                    for path in report_files
                ]

            original = stamps()
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(stamps(), original)

            # Live and repository agree; only the recorded manifest is stale.
            for path in (deploy / "models.json", live / "models.json"):
                path.write_text('{"changed":true}')
            result = subprocess.run(
                command + ["--json"], capture_output=True, text=True, timeout=60
            )
            self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["status"], "drift")
            self.assertIn(
                {
                    "file": "models.json",
                    "problem": "repository snapshot differs from deployment manifest",
                },
                report["problems"],
            )
            self.assertEqual(stamps(), original)


    def test_snapshot_check_matches_the_live_install_when_present(self):
        live = Path(r"D:\Codex\strata")
        if not live.is_dir():
            self.skipTest("live Strata install not present on this host")
        result = subprocess.run(
            [sys.executable, "-B", str(SNAPSHOT), "--json"],
            capture_output=True,
            text=True,
            timeout=300,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "match")

if __name__ == "__main__":
    unittest.main()
