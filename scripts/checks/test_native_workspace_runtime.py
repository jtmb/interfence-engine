"""CPU-only native-bundle and recipe-transform contracts; never an engine load."""

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import native_workspace_runtime as native
import allocation_adapters as allocation
import qwen36_allocation_guard as guard
import guarded_qwen_backend as managed


class NativeWorkspaceRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="native-workspace-contract-", dir=r"D:\Codex\strata\state\tmp"
        )
        self.root = Path(self.temp.name)
        self.base = self.root / "original"
        self.base.mkdir()
        self.runtime = self.root / "stage/runtime"
        self.runtime.mkdir(parents=True)
        for name, value in (
            ("llama-server.exe", b"fixture server"),
            ("ggml.dll", b"fixture core"),
            ("ggml-vulkan.dll", b"original vulkan"),
        ):
            (self.base / name).write_bytes(value)
            (self.runtime / name).write_bytes(value)
        (self.runtime / "ggml-vulkan.dll").write_bytes(b"reviewed native fixture")
        self.manifest = self.root / "manifest.json"
        self.data = {
            "state": "built_not_model_qualified",
            "native_policy_cpu_tests": True,
            "runtime_directory": str(self.runtime),
            "output_owner_root": str(self.root / "stage"),
            "files": [
                {
                    "name": p.name,
                    "bytes": p.stat().st_size,
                    "sha256": hashlib.sha256(p.read_bytes()).hexdigest(),
                }
                for p in sorted(self.runtime.iterdir())
            ],
        }
        self.descriptor = {
            "adapter": native.ADAPTER,
            "manifest": str(self.manifest),
            "mode": "measure",
        }
        self.junctions = []
        self.save_manifest()
        self.owner = patch.object(native, "OWNED_STAGE_ROOT", self.root)
        self.owner.start()
        self.plan = {
            "exe": str(self.base / "llama-server.exe"),
            "argv": [
                "--load-mode",
                "none",
                "--ctx-size",
                "131072",
                "--alias",
                "canonical-fixture",
            ],
            "environment_overrides": {"EXISTING_RECIPE_FLAG": "unchanged"},
            "artifact_kind": "cybertiel-mtp-q4xl-v1",
            "allocation_capabilities": {
                "adapter": "llamacpp-file-backed-v1",
                "interactive_default": "file-backed",
            },
        }

    def tearDown(self):
        self.owner.stop()
        for link in reversed(self.junctions):
            if os.path.lexists(link):
                os.rmdir(link)
        self.temp.cleanup()

    def save_manifest(self):
        self.manifest.write_text(json.dumps(self.data))
        self.descriptor["manifest_sha256"] = hashlib.sha256(
            self.manifest.read_bytes()
        ).hexdigest()

    def junction(self, link, target):
        """A real Windows junction canary; skip only where the host refuses one."""
        target.mkdir(parents=True, exist_ok=True)
        if os.name != "nt":
            self.skipTest("junction canary requires Windows")
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if result.returncode:
            self.skipTest(
                "junction unavailable: " + (result.stderr or result.stdout).strip()
            )
        self.junctions.append(Path(link))
        return Path(link)

    def counted_open(self):
        """Record every Path.open; the manifest open and each member read_bytes both use it."""
        opened = []
        real = Path.open

        def counted(path, *args, **kwargs):
            opened.append(path)
            return real(path, *args, **kwargs)

        return opened, patch.object(Path, "open", counted)

    def test_round_trip_changes_only_native_exe_environment_and_private_alias(self):
        effective = native.prepare_plan(
            self.plan, self.descriptor, "future-model-private-diagnostic"
        )
        self.assertEqual(effective["argv"][2:4], ["--ctx-size", "131072"])
        self.assertEqual(
            effective["environment_overrides"]["EXISTING_RECIPE_FLAG"], "unchanged"
        )
        self.assertEqual(native.restore_plan(effective), self.plan)
        self.assertNotIn("native_workspace_adapter", self.plan)

    def test_full_original_authority_is_checked_after_both_exact_adapters(self):
        prepared = native.prepare_plan(self.plan, self.descriptor, "private-fixture")
        mapped = allocation.prepare_interactive_allocation(prepared)
        with patch("cybertiel_model.verify_artifact") as verify:
            guard.verify_artifact(mapped)
            verify.assert_called_once()
            restored = verify.call_args.args[0]
            self.assertEqual(restored["exe"], self.plan["exe"])
            self.assertEqual(restored["argv"], self.plan["argv"])
            self.assertEqual(
                restored["environment_overrides"], self.plan["environment_overrides"]
            )

    def test_private_selector_reuses_existing_canonical_model_adapter(self):
        config = {
            "engine": "llamacpp",
            "qwen_guard": "cybertiel-conservative-v1",
            "model_name": "canonical-fixture",
            "native_workspace": self.descriptor,
        }
        with (
            patch.object(managed, "owned_profile", side_effect=lambda c: c),
            patch("cybertiel_model.runtime_plan", return_value=self.plan) as base,
        ):
            result = managed.runtime_plan(config, "private-selector", 19082)
        expected = {k: v for k, v in config.items() if k != "native_workspace"}
        base.assert_called_once_with(expected, "canonical-fixture", 19082)
        self.assertEqual(result["argv"][-1], "private-selector")

    def test_mutated_settings_alias_mode_or_bundle_fail_closed(self):
        effective = native.prepare_plan(self.plan, self.descriptor, "private-selector")
        for mutation in ("context", "alias", "environment", "exe"):
            broken = copy.deepcopy(effective)
            if mutation == "context":
                broken["argv"][3] = "8192"
            elif mutation == "alias":
                broken["argv"][-1] = "other"
            elif mutation == "environment":
                broken["environment_overrides"][native.MODE_ENV] = "off"
            else:
                broken["exe"] = str(self.base / "llama-server.exe")
            with self.assertRaises(ValueError):
                native.restore_plan(broken)
        (self.runtime / "ggml.dll").write_bytes(b"changed native dependency")
        with self.assertRaises(ValueError):
            native.restore_plan(effective)

    def test_unknown_backends_unqualified_or_escaping_roots_and_extra_members_rejected(
        self,
    ):
        for descriptor in (
            {**self.descriptor, "adapter": "unimplemented"},
            {**self.descriptor, "mode": "disabled"},
            {**self.descriptor, "unreviewed": True},
        ):
            with self.assertRaises(ValueError):
                native.prepare_plan(self.plan, descriptor, "diagnostic")
        self.data["output_owner_root"] = str(self.root.parent)
        self.save_manifest()
        with self.assertRaises(ValueError):
            native.prepare_plan(self.plan, self.descriptor, "diagnostic")
        self.data["output_owner_root"] = str(self.root / "stage")
        self.save_manifest()
        (self.runtime / "unreviewed.dll").write_bytes(b"not approved")
        with self.assertRaises(ValueError):
            native.prepare_plan(self.plan, self.descriptor, "diagnostic")

    def test_benchmark_override_and_unreviewed_recipe_flags_are_not_bypassed(self):
        with self.assertRaises(ValueError):
            native.prepare_plan(
                {**self.plan, "benchmark_guard": {}}, self.descriptor, "diagnostic"
            )
        with self.assertRaises(ValueError):
            native.prepare_plan(
                {**self.plan, "environment_overrides": {native.MODE_ENV: "adaptive"}},
                self.descriptor,
                "diagnostic",
            )

    def test_manifest_must_be_a_plain_contained_file_before_any_read(self):
        with tempfile.TemporaryDirectory(
            prefix="native-workspace-outside-", dir=self.root.parent
        ) as folder:
            outside = Path(folder) / "manifest.json"
            outside.write_text(json.dumps(self.data))
            descriptor = {
                **self.descriptor,
                "manifest": str(outside),
                "manifest_sha256": hashlib.sha256(outside.read_bytes()).hexdigest(),
            }
            opened, intercept = self.counted_open()
            with intercept, self.assertRaisesRegex(ValueError, "trusted root"):
                native.prepare_plan(self.plan, descriptor, "diagnostic")
            self.assertEqual(opened, [])
        self.descriptor["manifest"] = str(self.root)
        with self.assertRaisesRegex(ValueError, "plain file"):
            native.prepare_plan(self.plan, self.descriptor, "diagnostic")

    def test_manifest_junction_traversal_is_refused_before_read(self):
        with tempfile.TemporaryDirectory(
            prefix="native-workspace-target-", dir=self.root.parent
        ) as folder:
            target = Path(folder)
            (target / "manifest.json").write_text(json.dumps(self.data))
            link = self.junction(self.root / "manifest-junction", target)
            descriptor = {
                **self.descriptor,
                "manifest": str(link / "manifest.json"),
                "manifest_sha256": hashlib.sha256(
                    (target / "manifest.json").read_bytes()
                ).hexdigest(),
            }
            opened, intercept = self.counted_open()
            with intercept, self.assertRaisesRegex(ValueError, "trusted root"):
                native.prepare_plan(self.plan, descriptor, "diagnostic")
            self.assertEqual(opened, [])

    def test_redirected_trusted_anchor_is_refused_before_resolve_or_read(self):
        with tempfile.TemporaryDirectory(
            prefix="native-workspace-anchor-", dir=self.root.parent
        ) as folder:
            target = Path(folder)
            runtime = target / "stage/runtime"
            runtime.mkdir(parents=True)
            for path in self.runtime.iterdir():
                (runtime / path.name).write_bytes(path.read_bytes())
            manifest = target / "manifest.json"
            manifest.write_text(
                json.dumps(
                    {
                        **self.data,
                        "output_owner_root": str(target / "stage"),
                        "runtime_directory": str(runtime),
                    }
                )
            )
            link = self.junction(self.root.parent / "anchor-redirect", target)
            descriptor = {
                **self.descriptor,
                "manifest": str(link / "manifest.json"),
                "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
            }
            for anchor in (link, link / "stage"):
                opened, intercept = self.counted_open()
                with patch.object(native, "OWNED_STAGE_ROOT", anchor), intercept:
                    with self.assertRaisesRegex(ValueError, "plain directory"):
                        native.prepare_plan(self.plan, descriptor, "diagnostic")
                self.assertEqual(opened, [])

    def test_oversized_manifest_is_refused_even_with_matching_pin(self):
        self.manifest.write_text(
            json.dumps({**self.data, "padding": "x" * native.MANIFEST_LIMIT})
        )
        self.descriptor["manifest_sha256"] = hashlib.sha256(
            self.manifest.read_bytes()
        ).hexdigest()
        with self.assertRaisesRegex(ValueError, "manifest changed"):
            native.prepare_plan(self.plan, self.descriptor, "diagnostic")

    def test_declared_owner_and_runtime_junction_escapes_are_refused(self):
        with tempfile.TemporaryDirectory(
            prefix="native-workspace-target-", dir=self.root.parent
        ) as folder:
            target = Path(folder)
            (target / "sub").mkdir()
            owner = self.junction(self.root / "owner-junction", target)
            self.data["output_owner_root"] = str(owner / "sub")
            self.save_manifest()
            with self.assertRaisesRegex(ValueError, "trusted root"):
                native.prepare_plan(self.plan, self.descriptor, "diagnostic")
            self.data["output_owner_root"] = str(self.root / "stage")
            runtime = self.junction(self.root / "stage/runtime-junction", target)
            self.data["runtime_directory"] = str(runtime / "sub")
            self.save_manifest()
            with self.assertRaisesRegex(ValueError, "trusted root"):
                native.prepare_plan(self.plan, self.descriptor, "diagnostic")

    def test_member_junction_escape_is_refused_before_hash(self):
        with tempfile.TemporaryDirectory(
            prefix="native-workspace-member-", dir=self.root.parent
        ) as folder:
            target = Path(folder)
            payload = target / "payload.dll"
            payload.write_bytes(b"outside payload")
            self.junction(self.runtime / "linked.dll", target)
            self.data["files"].append(
                {
                    "name": "linked.dll",
                    "bytes": payload.stat().st_size,
                    "sha256": hashlib.sha256(payload.read_bytes()).hexdigest(),
                }
            )
            self.save_manifest()
            opened, intercept = self.counted_open()
            with intercept, self.assertRaisesRegex(ValueError, "plain file"):
                native.prepare_plan(self.plan, self.descriptor, "diagnostic")
            self.assertEqual(opened[0].name, "manifest.json")
            self.assertNotIn("linked.dll", [p.name for p in opened])

    def test_member_names_refuse_traversal_stream_device_and_case_aliases(self):
        rows = list(self.data["files"])
        for bad in (
            "..\\escape.dll",
            "/escape.dll",
            "ggml.dll:stream",
            "ggml.dll.",
            "NUL",
            "C:ggml.dll",
            "ggml.dll ",
        ):
            self.data["files"] = rows + [{"name": bad, "bytes": 1, "sha256": "0" * 64}]
            self.save_manifest()
            with self.subTest(name=bad), self.assertRaises(ValueError):
                native.prepare_plan(self.plan, self.descriptor, "diagnostic")
        self.data["files"] = rows + [
            {
                "name": rows[0]["name"].upper(),
                "bytes": rows[0]["bytes"],
                "sha256": rows[0]["sha256"],
            }
        ]
        self.save_manifest()
        with self.assertRaises(ValueError):
            native.prepare_plan(self.plan, self.descriptor, "diagnostic")

    def test_member_must_be_a_plain_regular_file(self):
        (self.runtime / "trap.dll").mkdir()
        self.data["files"].append({"name": "trap.dll", "bytes": 0, "sha256": "0" * 64})
        self.save_manifest()
        with self.assertRaisesRegex(ValueError, "plain file"):
            native.prepare_plan(self.plan, self.descriptor, "diagnostic")


if __name__ == "__main__":
    unittest.main()
