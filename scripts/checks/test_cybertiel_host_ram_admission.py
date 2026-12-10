"""CPU-only declaration contract for host RAM admission on the installed bundle."""

import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/runtime"))
import allocation_adapters as allocation
import native_allocation_runtime as native
from interactive_guard_settings import defaults

PROFILES = ROOT / "deploy/profiles"
DECLARED = ROOT / "deploy/declarations/cybertiel-host-ram-admission-installed-v1.json"
HISTORICAL = PROFILES / "cybertiel-host-ram-v1-candidate.json"
HISTORICAL_CONTROL = PROFILES / "cybertiel-host-ram-v1-control.json"
RETAINED = (
    PROFILES / "cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-adaptive-v1.json"
)
FAST = PROFILES / "cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-v1.json"
COMMIT = (
    PROFILES
    / "cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-adaptive-cold-mtp-v3.json"
)

INSTALLED = Path(
    r"D:\Codex\strata\native-allocation\mtp-cold-boundary-v1\runtime-bundle.json"
)
BASELINE = Path(r"D:\Codex\strata\model-console\expert-stream-pageable-build\runtime")
INSTALLED_SHA256 = "b8dc8bc30e19aea78ebed8d898f93097e2a9d3c7366167321f0cd612b9fe41e9"
VULKAN_SHA256 = "e2544679e778277ec2fe0530909445548b64db5b659729d3ad80dca009813f91"
ADAPTER = "vulkan-host-ram-admission-v1"
HISTORICAL_SHA256 = "60c054d4d5b82e82a217f70866acc3570bcf9fad879e21e0651e8d1e8afcca5e"
HISTORICAL_CONTROL_SHA256 = (
    "d54ac2fe96f611db0325c3800673db128dcc6a015cfec1b02f0003b73a6de225"
)
RETAINED_SHA256 = "06e833994f37755050e6426d424fc7dc5f4a31d13749081fc0b9e98e6abc6b77"
COMMIT_SHA256 = "d4f491e38431178622573a67a87344b6ae8490d65e9c91dbf83242d753d39d39"


def load(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def interactive_plan(exe):
    return {
        "exe": exe,
        "argv": ["--load-mode", "none", "--ctx-size", "131072", "--alias", "canonical"],
        "artifact_kind": "cybertiel-mtp-q4xl-v1",
        "environment_overrides": {"EXISTING_FLAG": "unchanged"},
        "effective_interactive_policy": defaults(),
    }


class HostRamAdmissionDeclarationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(
            prefix="host-ram-admission-", dir=os.environ.get("STRATA_TEST_TMP")
        )
        self.root = Path(self.temp.name)
        self.base = self.root / "original"
        self.base.mkdir()
        self.runtime = self.root / "stage/runtime"
        self.runtime.mkdir(parents=True)
        for name in (
            "llama-server.exe",
            "ggml.dll",
            "ggml-vulkan.dll",
            "llama.dll",
            "llama-common.dll",
            "llama-server-impl.dll",
            "mtmd.dll",
        ):
            (self.base / name).write_bytes(b"original " + name.encode())
            (self.runtime / name).write_bytes((self.base / name).read_bytes())
        (self.runtime / "ggml-vulkan.dll").write_bytes(b"candidate host admission")
        self.manifest = self.runtime.parent / "runtime-bundle.json"
        self.data = {
            "state": "built_not_model_qualified",
            "native_policy_cpu_tests": True,
            "model_loaded": False,
            "installed_runtime_unchanged": True,
            "runtime_directory": str(self.runtime),
            "host_commit_admission": {
                "changed_sources": ["ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp"],
                "runtime_environment_flag": native.ENV,
                "cpu_receipt_sha256": "a" * 64,
            },
            "files": [],
        }
        self.descriptor = {
            "adapter": ADAPTER,
            "manifest": str(self.manifest),
            "host_ram_admission": True,
        }
        self.plan = interactive_plan(str(self.base / "llama-server.exe"))

    def tearDown(self):
        self.temp.cleanup()

    def owned(self):
        owner = patch.object(native, "OWNED_ROOT", self.root)
        owner.start()
        self.addCleanup(owner.stop)

    def save(self):
        self.data["files"] = [
            {
                "name": path.name,
                "bytes": path.stat().st_size,
                "sha256": digest(path),
            }
            for path in sorted(self.runtime.iterdir())
        ]
        self.manifest.write_text(json.dumps(self.data))
        self.descriptor["manifest_sha256"] = digest(self.manifest)

    def test_declared_adapter_needs_only_the_vulkan_member_and_its_host_commit(self):
        self.owned()
        self.save()
        prepared = native.prepare_plan(self.plan, self.descriptor, "declared")
        self.assertEqual(native.CHANGED_MEMBERS[ADAPTER], {"ggml-vulkan.dll"})
        environment, record = native.environment_for_plan(prepared, defaults(), {})
        self.assertEqual(environment[native.ENV], "1;200000000;200000000;30000")
        self.assertEqual(environment[native.RAM_ENV], "1;200000000;200000000;30000")
        self.assertEqual(record["adapter"], ADAPTER)
        prepared["native_allocation_admission"] = record
        self.assertEqual(native.restore_plan(prepared), self.plan)

    def test_any_other_bundle_member_or_declaration_is_refused(self):
        self.owned()
        self.save()
        native.prepare_plan(self.plan, self.descriptor, "declared")

        (self.runtime / "ggml-vulkan.dll").write_bytes(b"different vulkan bytes")
        with self.assertRaisesRegex(ValueError, "bundle changed"):
            native.prepare_plan(self.plan, self.descriptor, "declared")
        (self.runtime / "ggml-vulkan.dll").write_bytes(b"candidate host admission")

        (self.runtime / "llama.dll").write_bytes(b"second changed member")
        self.save()
        with self.assertRaisesRegex(ValueError, "changed members"):
            native.prepare_plan(self.plan, self.descriptor, "declared")
        (self.runtime / "llama.dll").write_bytes((self.base / "llama.dll").read_bytes())
        self.save()

        good = digest(self.manifest)
        for value, error in (
            ("0" * 64, "build receipt changed"),
            ("0" * 63, "build receipt changed"),
        ):
            self.descriptor["manifest_sha256"] = value
            with self.assertRaisesRegex(ValueError, error):
                native.prepare_plan(self.plan, self.descriptor, "declared")
        self.descriptor["manifest_sha256"] = good

        for key, value, error in (
            ("adapter", native.HOST_RAM_ADAPTER, "Unreviewed"),
            (
                "host_ram_admission",
                1,
                "Explicit host RAM admission selection required",
            ),
        ):
            original = self.descriptor[key]
            self.descriptor[key] = value
            with self.assertRaisesRegex(ValueError, error):
                native.prepare_plan(self.plan, self.descriptor, "declared")
            self.descriptor[key] = original

        self.descriptor["sampler_backup_elision"] = True
        with self.assertRaisesRegex(ValueError, "Unreviewed"):
            native.prepare_plan(self.plan, self.descriptor, "declared")
        del self.descriptor["sampler_backup_elision"]

        for key, value in (
            ("runtime_environment_flag", native.RAM_ENV),
            ("changed_sources", ["common/speculative.cpp"]),
            ("cpu_receipt_sha256", "not-a-hash"),
            ("cpu_receipt_sha256", None),
        ):
            original = self.data["host_commit_admission"][key]
            self.data["host_commit_admission"][key] = value
            self.save()
            with self.assertRaisesRegex(ValueError, "host commit admission"):
                native.prepare_plan(self.plan, self.descriptor, "declared")
            self.data["host_commit_admission"][key] = original

        del self.data["host_commit_admission"]
        self.save()
        with self.assertRaisesRegex(ValueError, "host commit admission"):
            native.prepare_plan(self.plan, self.descriptor, "declared")

    def test_ram_environment_is_set_only_for_the_explicit_declaration(self):
        self.owned()
        self.save()
        base = {
            "adapter": native.ADAPTER,
            "manifest": str(self.manifest),
            "manifest_sha256": digest(self.manifest),
        }
        base_plan = native.prepare_plan(self.plan, base, "base")
        base_env, base_record = native.environment_for_plan(base_plan, defaults(), {})
        self.assertEqual(base_env[native.ENV], "1;200000000;200000000;30000")
        self.assertNotIn(native.RAM_ENV, base_env)
        self.assertEqual(base_record["adapter"], native.ADAPTER)

        self.descriptor["host_ram_admission"] = False
        control = native.prepare_plan(self.plan, self.descriptor, "control")
        control_env, control_record = native.environment_for_plan(
            control, defaults(), {}
        )
        self.assertEqual(control_env, base_env)
        self.assertEqual(control_record, base_record)

        self.descriptor["host_ram_admission"] = True
        candidate = native.prepare_plan(self.plan, self.descriptor, "candidate")
        candidate_env, candidate_record = native.environment_for_plan(
            candidate, defaults(), {}
        )
        self.assertEqual(
            candidate_env,
            {**base_env, native.RAM_ENV: "1;200000000;200000000;30000"},
        )
        self.assertEqual(candidate_record["adapter"], ADAPTER)
        with self.assertRaisesRegex(ValueError, "Inherited native RAM"):
            native.environment_for_plan(
                candidate, defaults(), {native.RAM_ENV: "1;0;0;0"}
            )
        self.assertEqual(
            native.enabled_ram_adapter(
                {"adapter": native.HOST_RAM_ADAPTER, "host_ram_admission": True}
            ),
            native.HOST_RAM_ADAPTER,
        )
        self.assertIsNone(
            native.enabled_ram_adapter(
                {"adapter": native.HOST_RAM_ADAPTER, "host_ram_admission": False}
            )
        )

    def test_default_paths_keep_todays_behaviour(self):
        self.assertEqual(digest(RETAINED), RETAINED_SHA256)
        self.assertEqual(
            digest(FAST),
            "cf01631f246b036192bc5be6af8817685d9ed783d40da3cbb5253c3f95b21ad3",
        )
        for path in (RETAINED, FAST):
            self.assertNotIn("native_allocation", load(path))
        plain = {"exe": "llama-server.exe", "argv": ["--load-mode", "none"]}
        self.assertEqual(allocation.prepare_interactive_allocation(plain), plain)
        self.assertEqual(native.policy_record(defaults())["adapter"], native.ADAPTER)
        self.assertNotIn("ram_floor_bytes", native.policy_record(defaults()))
        self.assertEqual(
            native.policy_record(defaults(), True)["adapter"], native.HOST_RAM_ADAPTER
        )

    def test_composite_members_and_gates_are_absent_from_the_installed_bundle(self):
        if not INSTALLED.is_file() or not BASELINE.is_dir():
            self.skipTest("installed native allocation bundle not present on this host")
        self.assertEqual(digest(INSTALLED), INSTALLED_SHA256)
        manifest = load(INSTALLED)
        rows = {row["name"]: row["sha256"] for row in manifest["files"]}
        self.assertEqual(rows["ggml-vulkan.dll"], VULKAN_SHA256)
        for name in (
            "llama.dll",
            "llama-common.dll",
            "llama-server-impl.dll",
            "mtmd.dll",
        ):
            self.assertEqual(rows[name], digest(BASELINE / name))
        self.assertIn("host_commit_admission", manifest)
        for key in (
            "host_ram_admission",
            "sampler_backup_boundary",
            "mtp_cold_boundary",
            "cpu_projector_mapping",
            "memory_policy",
            "buffer_packing",
            "kv_memory_priority",
        ):
            self.assertNotIn(key, manifest)
        historical = load(HISTORICAL)
        self.assertEqual(digest(HISTORICAL), HISTORICAL_SHA256)
        self.assertEqual(digest(HISTORICAL_CONTROL), HISTORICAL_CONTROL_SHA256)
        self.assertEqual(
            set(historical["native_allocation"]),
            {
                "adapter",
                "manifest",
                "manifest_sha256",
                "sampler_backup_elision",
                "openmp_wait",
                "vulkan_suballocation_bytes",
                "vulkan_memory_policy",
                "cpu_projector_mapping",
                "host_ram_admission",
            },
        )
        self.assertNotEqual(
            historical["native_allocation"]["manifest_sha256"], INSTALLED_SHA256
        )

    def test_installed_declaration_validates_and_refuses_another_pin(self):
        if not INSTALLED.is_file() or not BASELINE.is_dir():
            self.skipTest("installed native allocation bundle not present on this host")
        self.assertEqual(digest(INSTALLED), INSTALLED_SHA256)
        profile = load(DECLARED)
        descriptor = profile["native_allocation"]
        self.assertEqual(
            descriptor,
            {
                "adapter": ADAPTER,
                "manifest": str(INSTALLED),
                "manifest_sha256": INSTALLED_SHA256,
                "host_ram_admission": True,
            },
        )
        plan = interactive_plan(profile["exe"])
        prepared = native.prepare_plan(plan, descriptor, "declared")
        self.assertEqual(
            prepared["exe"], str(INSTALLED.parent / "runtime" / "llama-server.exe")
        )
        environment, record = native.environment_for_plan(prepared, defaults(), {})
        self.assertEqual(environment[native.ENV], "1;200000000;200000000;30000")
        self.assertEqual(environment[native.RAM_ENV], "1;200000000;200000000;30000")
        self.assertEqual(record["adapter"], ADAPTER)
        prepared["native_allocation_admission"] = record
        self.assertEqual(native.restore_plan(prepared), plan)

        for value, error in (
            ("0" * 64, "build receipt changed"),
            (INSTALLED_SHA256[:-1] + "0", "build receipt changed"),
        ):
            with self.assertRaisesRegex(ValueError, error):
                native.prepare_plan(
                    plan, {**descriptor, "manifest_sha256": value}, "declared"
                )
        with self.assertRaisesRegex(ValueError, "outside the owned"):
            native.prepare_plan(
                plan,
                {
                    **descriptor,
                    "manifest": r"H:\AgentArtifacts\projects\veyra\tests\runtime-manifest.json",
                },
                "declared",
            )
        self.assertEqual(digest(INSTALLED), INSTALLED_SHA256)

    def test_installed_commit_profile_stays_on_the_default_no_ram_path(self):
        if not INSTALLED.is_file() or not BASELINE.is_dir():
            self.skipTest("installed native allocation bundle not present on this host")
        self.assertEqual(digest(COMMIT), COMMIT_SHA256)
        profile = load(COMMIT)
        descriptor = profile["native_allocation"]
        self.assertEqual(descriptor["adapter"], native.ADAPTER)
        prepared = native.prepare_plan(
            interactive_plan(profile["exe"]), descriptor, "canonical"
        )
        environment, record = native.environment_for_plan(prepared, defaults(), {})
        self.assertNotIn(native.RAM_ENV, environment)
        self.assertEqual(record["adapter"], native.ADAPTER)
        self.assertEqual(environment[native.ENV], "1;200000000;200000000;30000")


if __name__ == "__main__":
    unittest.main()
