"""Offline declaration and rehearsal tests using synthetic inputs."""

from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts/benchmarks"))
import cybertiel_host_ram_preflight as preflight
from interactive_guard_settings import defaults, resolve


PROFILES = ROOT / "deploy/profiles"
CONTROL = PROFILES / "cybertiel-host-ram-v1-control.json"
CANDIDATE = PROFILES / "cybertiel-host-ram-v1-candidate.json"
VERIFIER = ROOT / "scripts/benchmarks/verifiers/verify_intervals_v2.py"
GIB = 2**30


def digest(data):
    return hashlib.sha256(data).hexdigest()


class HostRamPreflightTests(unittest.TestCase):
    def setUp(self):
        self.control = json.loads(CONTROL.read_bytes())
        self.candidate = json.loads(CANDIDATE.read_bytes())
        for profile in (self.control, self.candidate):
            profile["native_allocation"]["manifest"] = (
                r"D:\Codex\strata\native-allocation\future-reviewed\runtime-bundle.json"
            )
            profile["native_allocation"]["manifest_sha256"] = "a" * 64
        temp = tempfile.TemporaryDirectory(
            prefix="host-ram-preflight-", dir=os.environ.get("STRATA_TEST_TMP")
        )
        self.addCleanup(temp.cleanup)
        self.reference = Path(temp.name) / "reference.json"
        self.prompt = "Synthetic prompt for the offline selector."
        self.request = preflight.coding.request("frozen-fixture", self.prompt)
        self.request_pin = digest(json.dumps(self.request, sort_keys=True).encode())
        self.reference_data = {
            "requests": [self.request, None],
            "request_sha256": [self.request_pin, None],
            "raw_counts": [8348, None],
        }
        self.save_reference()
        pins = patch.multiple(
            preflight,
            REQUEST_SHA256=self.request_pin,
            CANDIDATE_PROMPT_SHA256=digest(self.prompt.encode()),
        )
        pins.start()
        self.addCleanup(pins.stop)

    def save_reference(self):
        self.reference.write_text(json.dumps(self.reference_data), encoding="utf-8")

    def test_declaration_is_offline_and_requires_independent_receipts(self):
        bundle = {
            "manifest": self.control["native_allocation"]["manifest"],
            "manifest_sha256": "a" * 64,
        }
        with patch.object(
            preflight, "_installed_manifest", return_value=bundle
        ) as installed:
            declaration = preflight.declare(
                self.control, self.candidate, self.reference, VERIFIER
            )
        installed.assert_called_once_with(
            self.control["native_allocation"],
            self.control["exe"],
            self.control["exe_sha256"],
        )
        self.assertEqual(declaration["bundle"], bundle)
        self.assertFalse(declaration["execution_authorized"])
        self.assertEqual(declaration["positions_executed"], 0)
        self.assertEqual([row["arm"] for row in declaration["positions"]], list("BAAB"))
        self.assertEqual(
            len({row["required_receipt"] for row in declaration["positions"]}), 4
        )
        self.assertIs(declaration["arms"]["A"]["host_ram_admission"], False)
        self.assertIs(declaration["arms"]["B"]["host_ram_admission"], True)
        self.assertEqual(
            declaration["frozen_request"]["request_sha256"], self.request_pin
        )
        self.assertEqual(declaration["frozen_request"]["templated_prompt_tokens"], 8538)
        self.assertEqual(declaration["frozen_request"]["maximum_output_tokens"], 8192)

    def test_historical_pair_fails_before_any_resolution_of_historical_bundle(self):
        with patch.object(
            Path, "resolve", side_effect=AssertionError("unexpected path resolution")
        ):
            with self.assertRaisesRegex(ValueError, "Historical H: host-RAM bundle"):
                preflight.declare(
                    json.loads(CONTROL.read_bytes()),
                    json.loads(CANDIDATE.read_bytes()),
                    Path("unused-reference"),
                    Path("unused-verifier"),
                )

    def test_bundle_pin_and_exact_types_are_part_of_arm_equivalence(self):
        for key, value, error in (
            ("host_ram_admission", 1, "Arm B requires host_ram_admission=true"),
            ("manifest_sha256", "b" * 64, "must differ only"),
            ("manifest", r"D:\different\runtime-bundle.json", "must differ only"),
            ("sampler_backup_elision", 1, "must differ only"),
        ):
            with self.subTest(key=key):
                candidate = deepcopy(self.candidate)
                candidate["native_allocation"][key] = value
                with self.assertRaisesRegex(ValueError, error):
                    preflight.declare(self.control, candidate, self.reference, VERIFIER)
        self.control["max_context"] = self.candidate["max_context"] = 8192
        with self.assertRaisesRegex(ValueError, "pinned CyberTiel recipe"):
            preflight.declare(self.control, self.candidate, self.reference, VERIFIER)

    def test_frozen_body_and_raw_count_are_checked(self):
        self.request["cache_prompt"] = True
        self.save_reference()
        with self.assertRaisesRegex(ValueError, "Frozen 8K request body"):
            preflight.declare(self.control, self.candidate, self.reference, VERIFIER)
        self.request["cache_prompt"] = False
        self.reference_data["raw_counts"][0] = 8349
        self.save_reference()
        with self.assertRaisesRegex(ValueError, "raw token count differs"):
            preflight.declare(self.control, self.candidate, self.reference, VERIFIER)

    def test_profile_path_pin_and_exact_verifier(self):
        with self.assertRaisesRegex(ValueError, "Profile SHA-256 differs"):
            preflight.declare(
                CONTROL, CANDIDATE, self.reference, VERIFIER, control_sha256="f" * 64
            )
        with self.assertRaisesRegex(
            ValueError, "Independent interval verifier SHA-256 differs"
        ):
            preflight.declare(
                self.control, self.candidate, self.reference, self.reference
            )


class HostRamPositionDriverTests(unittest.TestCase):
    def test_shared_reasoning_budget_preserves_base_argv_and_refuses_conflict(self):
        from host_ram_generation import comparison_argv, verify_comparison_argv

        base = ["--ctx-size", "131072"]
        result = comparison_argv(base)
        self.assertEqual(result, base + ["--reasoning-budget", "6144"])
        self.assertEqual(base, ["--ctx-size", "131072"])
        verify_comparison_argv(result)
        with self.assertRaisesRegex(ValueError, "already sets"):
            comparison_argv(result)
        with self.assertRaisesRegex(ValueError, "pinned reasoning budget"):
            verify_comparison_argv(base + ["--reasoning-budget", "4096"])

    def test_driver_stops_after_any_refusal_failure_or_unretired_position(self):
        for stopped in range(1, 5):
            for fault in ("strict", "saved", "failed", "unretired"):
                with self.subTest(position=stopped, fault=fault):
                    calls = []

                    def position(index, arm):
                        calls.append(arm)
                        row = dict(
                            status="passed",
                            retired=True,
                            exact_engine_retired=True,
                            guard_settings_unchanged=True,
                            protected_files_unchanged=True,
                            guard_outcome=dict(
                                status="bounded_inference_completed",
                                comparison_saved_policy={"ram_stop_bytes": 200_000_000},
                            ),
                        )
                        if index == stopped:
                            if fault in ("strict", "saved"):
                                row["guard_outcome"]["comparison_guard_refusals"] = {
                                    fault: "limit"
                                }
                            elif fault == "failed":
                                row["status"] = "failed"
                            else:
                                row["exact_engine_retired"] = False
                        return row

                    self.assertEqual(len(preflight.drive_positions(position)), stopped)
                    self.assertEqual("".join(calls), "BAAB"[:stopped])


class HostRamRehearsalTests(unittest.TestCase):
    def setUp(self):
        self.saved = resolve(defaults(), require_vram=False, limit_shared=False)

    def trace(self, *, shared=0):
        return [
            (
                now,
                {
                    "at": now,
                    "available_ram": (12 if now == 100 else 6) * GIB,
                    "committed": 20 * GIB,
                    "commit_limit": 32 * GIB,
                    "gpu_dedicated": GIB,
                    "gpu_shared": shared,
                    "gpu_total": 20 * GIB,
                    "pages_input": 0,
                    "pages_output": 0,
                    "events_ok": True,
                    "new_errors": [],
                },
            )
            for now in (100, 101, 102)
        ]

    def test_complete_rehearsal_uses_fresh_baselines_in_declaration_order(self):
        traces = [self.trace(shared=index * GIB) for index in range(4)]
        result = preflight.rehearse_guards(traces, saved_policy=self.saved)
        self.assertEqual(result["state"], "synthetic_guard_rehearsal")
        self.assertFalse(result["execution_authorized"])
        self.assertFalse(result["bundle_qualified"])
        self.assertEqual(result["positions_executed"], 0)
        self.assertEqual(
            [
                (row["position"], row["arm"], row["state"])
                for row in result["positions"]
            ],
            [
                (1, "B", "passed"),
                (2, "A", "passed"),
                (3, "A", "passed"),
                (4, "B", "passed"),
            ],
        )

    def test_first_refusal_skips_remaining_samples_and_positions(self):
        for sample, phase, guard, available, changes in (
            (0, "admission", "strict", 7, {}),
            (1, "running", "strict", 4, {}),
            (
                2,
                "retirement",
                "saved",
                6,
                {"ram_admission_bytes": 10 * GIB, "ram_stop_bytes": 7 * GIB},
            ),
        ):
            with self.subTest(phase=phase):
                first = self.trace()
                second = self.trace()
                # Keep the running sample above the saved stop floor until the
                # intended retirement refusal.
                first[1][1]["available_ram"] = first[2][1]["available_ram"] = 9 * GIB
                second[1][1]["available_ram"] = 9 * GIB
                second[sample][1]["available_ram"] = available * GIB
                second[sample + 1 :] = [None] * (2 - sample)
                result = preflight.rehearse_guards(
                    [first, second, None, None], saved_policy={**self.saved, **changes}
                )
                positions = result["positions"]
                self.assertEqual(
                    [row["state"] for row in positions],
                    ["passed", "refused", "not_replayed", "not_replayed"],
                )
                self.assertEqual(positions[1]["phase"], phase)
                self.assertEqual(positions[1]["sample"], sample + 1)
                self.assertEqual(
                    positions[1]["guards"],
                    {guard: "physical RAM admission/early-stop limit"},
                )

    def test_unresolved_settings_refuse_the_rehearsal(self):
        positions = preflight.rehearse_guards(
            [self.trace(), None, None, None], saved_policy=defaults()
        )["positions"]
        self.assertEqual(positions[0]["state"], "refused")
        self.assertIn("resolved saved guard settings", positions[0]["error"])
        self.assertTrue(all(row["state"] == "not_replayed" for row in positions[1:]))


if __name__ == "__main__":
    unittest.main()
