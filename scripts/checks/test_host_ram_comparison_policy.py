"""Exercise both comparison guards using synthetic telemetry only."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
from host_ram_comparison_policy import HostRamComparisonPolicy
from interactive_guard_settings import defaults, resolve
from qwen36_allocation_guard import GIB, GuardError


MIB = 2**20


def sample(now=100.0, **changes):
    return {
        "available_ram": 12 * GIB,
        "committed": 20 * GIB,
        "commit_limit": 32 * GIB,
        "gpu_dedicated": GIB,
        "gpu_shared": 0,
        "gpu_total": 20 * GIB,
        "pages_input": 0,
        "pages_output": 0,
        "at": now,
        "events_ok": True,
        "new_errors": [],
        **changes,
    }


def comparison(**changes):
    saved = resolve({**defaults(), **changes}, require_vram=False, limit_shared=False)
    return HostRamComparisonPolicy(sample(), 100.0, saved_policy=saved)


class HostRamComparisonPolicyTests(unittest.TestCase):
    def test_saved_higher_cutoffs_block_admission_and_running(self):
        policy = comparison(
            ram_admission_bytes=10 * GIB,
            ram_stop_bytes=7 * GIB,
            commit_admission_bytes=10 * GIB,
            commit_stop_bytes=7 * GIB,
        )
        for admission, headroom in ((True, 9 * GIB), (False, 6 * GIB)):
            with self.subTest(admission=admission):
                self.assertEqual(
                    policy.check(
                        sample(available_ram=headroom), 100.0, admission=admission
                    ),
                    {"saved": "physical RAM admission/early-stop limit"},
                )
                self.assertEqual(
                    policy.check(
                        sample(committed=32 * GIB - headroom),
                        100.0,
                        admission=admission,
                    ),
                    {"saved": "commit headroom admission/early-stop limit"},
                )
                self.assertEqual(policy.check(sample(), 100.0, admission=admission), {})

    def test_strict_blocks_when_saved_policy_passes(self):
        policy = comparison()
        cases = (
            (
                True,
                sample(available_ram=8 * GIB - 1),
                "physical RAM admission/early-stop limit",
            ),
            (
                False,
                sample(committed=27 * GIB + 1),
                "commit headroom admission/early-stop limit",
            ),
            (
                False,
                sample(gpu_dedicated=20 * GIB - 1),
                "dedicated GPU headroom early-stop limit",
            ),
            (False, sample(gpu_shared=257 * MIB), "shared GPU growth hard limit"),
            (
                False,
                sample(new_errors=[dict(provider="Volsnap", id=25, level=2, record=1)]),
                "new WHEA/display/System error",
            ),
        )
        for admission, reading, reason in cases:
            with self.subTest(reason=reason):
                self.assertEqual(
                    policy.check(reading, 100.0, admission=admission),
                    {"strict": reason},
                )

    def test_both_guards_keep_independent_shared_growth_timers(self):
        policy = comparison(
            adaptive_residency_enabled=False,
            shared_gpu_growth_enabled=True,
            shared_gpu_sustained_seconds=1.0,
        )
        spill = {"gpu_shared": 160 * MIB}
        sustained = "sustained shared GPU growth"
        # The strict RAM refusal happens before its spill timer starts, but
        # the saved guard must still observe this sample and start its own.
        self.assertEqual(
            policy.check(sample(101.0, available_ram=4 * GIB, **spill), 101.0),
            {"strict": "physical RAM admission/early-stop limit"},
        )
        self.assertEqual(policy.check(sample(101.25, **spill), 101.25), {})
        self.assertEqual(
            policy.check(sample(101.75, **spill), 101.75), {"strict": sustained}
        )
        self.assertEqual(
            policy.check(sample(102.0, **spill), 102.0),
            {"strict": sustained, "saved": sustained},
        )
        self.assertEqual(policy.check(sample(102.25), 102.25), {})
        self.assertEqual(policy.check(sample(102.5, **spill), 102.5), {})

    def test_strict_paging_guard_still_blocks_when_saved_disables_paging(self):
        policy = comparison(paging_guard_enabled=False)
        pressure = {"pages_input": 2049, "pages_output": 257}
        self.assertEqual(
            policy.check(sample(101.0, **pressure), 101.0, mapped_file_reads=True), {}
        )
        self.assertEqual(
            policy.check(sample(103.0, **pressure), 103.0, mapped_file_reads=True),
            {"strict": "sustained hard-fault/write pressure"},
        )

    def test_unresolved_saved_settings_and_invalid_telemetry_raise(self):
        with self.assertRaisesRegex(GuardError, "resolved saved guard settings"):
            HostRamComparisonPolicy(sample(), 100.0, saved_policy=defaults())
        with self.assertRaisesRegex(GuardError, "Stale/future telemetry"):
            comparison().check(sample(), 102.0)


if __name__ == "__main__":
    unittest.main()
