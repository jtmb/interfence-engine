"""No-load fixtures: pure samples, injected processes, one harmless suspended Python child."""

import copy
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import qwen36_allocation_guard as g

CLEANUP = []


def sample(now=100.0, **changes):
    out = {
        "available_ram": 12 * g.GIB,
        "committed": 20 * g.GIB,
        "commit_limit": 48 * g.GIB,
        "gpu_dedicated": g.GIB,
        "gpu_shared": 100 * 2**20,
        "gpu_total": 20 * g.GIB,
        "pages_input": 0,
        "pages_output": 0,
        "at": now,
        "events_ok": True,
        "new_errors": [],
    }
    out.update(changes)
    return out


class PolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = g.Policy(sample(), 100.0)

    def test_only_exact_reviewed_volsnap25_is_nonfatal_for_interactive_use(self):
        from interactive_guard_settings import defaults

        event = dict(provider="Volsnap", id=25, level=2, record=193682)
        policy = g.Policy(sample(), 100.0, interactive_policy=defaults())
        self.assertIsNone(policy.check(sample(new_errors=[event]), 100.0))
        self.assertIn("error", self.policy.check(sample(new_errors=[event]), 100.0))
        for change in (
            {"provider": "Display"},
            {"id": 26},
            {"level": 1},
            {"record": None},
        ):
            self.assertIn(
                "error", policy.check(sample(new_errors=[{**event, **change}]), 100.0)
            )
        self.assertIn(
            "error",
            policy.check(
                sample(
                    new_errors=[
                        event,
                        dict(provider="Microsoft-Windows-WHEA-Logger", id=18),
                    ]
                ),
                100.0,
            ),
        )

    def test_reviewed_vgc_service_failure_is_warning_not_all_service_errors(self):
        from interactive_guard_settings import defaults

        event = dict(
            provider="Service Control Manager",
            id=7023,
            level=2,
            record=193690,
            service="vgc",
            service_error="%%1",
        )
        policy = g.Policy(sample(), 100.0, interactive_policy=defaults())
        self.assertIsNone(policy.check(sample(new_errors=[event]), 100.0))
        self.assertIn("error", self.policy.check(sample(new_errors=[event]), 100.0))
        for change in (
            {"service": "AMD Crash Defender Service"},
            {"service_error": "%%5"},
            {"record": True},
            {"level": 1},
            {"id": 7031},
            {"provider": "Display"},
            {"service": None},
        ):
            self.assertIn(
                "error", policy.check(sample(new_errors=[{**event, **change}]), 100.0)
            )

    def test_interactive_commit_uses_200mb_not_hidden_eight_or_five_gib_reserves(self):
        options = dict(
            interactive_physical_ram_floor_bytes=200_000_000,
            interactive_commit_floor_bytes=200_000_000,
        )
        policy = g.Policy(sample(), 100.0, **options)
        for admission in (False, True):
            for remaining in (7 * g.GIB, 4 * g.GIB, g.GIB, 200_000_001, 200_000_000):
                s = sample(available_ram=16 * g.GIB, committed=48 * g.GIB - remaining)
                self.assertIsNone(policy.check(s, 100.0, admission=admission))
            self.assertIn(
                "commit",
                policy.check(
                    sample(committed=48 * g.GIB - 199_999_999),
                    100.0,
                    admission=admission,
                ),
            )
        # The exact preserved abort sample must pass the repaired interactive path,
        # while remaining ineligible under the original benchmark commit policy.
        s = sample(available_ram=8_242_606_080, committed=48 * g.GIB - 4_561_575_936)
        self.assertIsNone(policy.check(s, 100.0))
        self.assertIn("commit", self.policy.check(s, 100.0))
        self.assertIn("GPU", policy.check(sample(gpu_dedicated=19.5 * g.GIB), 100.0))
        self.assertIn("shared", policy.check(sample(gpu_shared=400 * 2**20), 100.0))
        self.assertIn(
            "error", policy.check(sample(new_errors=[{"provider": "Display"}]), 100.0)
        )
        with self.assertRaises(g.GuardError):
            policy.check(sample(), 102.0)
        for invalid in (False, 0, 200 * 2**20, 200_000_000.0):
            with self.subTest(value=invalid), self.assertRaises(g.GuardError):
                g.Policy(
                    sample(),
                    100.0,
                    **{**options, "interactive_commit_floor_bytes": invalid},
                )
        with self.assertRaises(g.GuardError):
            g.Policy(sample(), 100.0, interactive_commit_floor_bytes=200_000_000)

    def test_owner_interactive_200mb_cutoff_is_exact_and_independent_of_commit_gpu_and_benchmarks(
        self,
    ):
        p = g.Policy(sample(), 100.0, interactive_physical_ram_floor_bytes=200_000_000)
        for admission in (False, True):
            for remaining in (
                10 * g.GIB,
                4.68 * g.GIB,
                g.GIB,
                200_000_001,
                200_000_000,
            ):
                self.assertIsNone(
                    p.check(sample(available_ram=remaining), 100.0, admission=admission)
                )
            self.assertIn(
                "RAM",
                p.check(sample(available_ram=199_999_999), 100.0, admission=admission),
            )
        self.assertIn("commit", p.check(sample(committed=43.1 * g.GIB), 100.0))
        self.assertIn("GPU", p.check(sample(gpu_dedicated=19.5 * g.GIB), 100.0))
        self.assertIn("shared", p.check(sample(gpu_shared=400 * 2**20), 100.0))
        self.assertIn(
            "RAM", self.policy.check(sample(available_ram=4.68 * g.GIB), 100.0)
        )
        self.assertIn(
            "RAM",
            self.policy.check(sample(available_ram=7.9 * g.GIB), 100.0, admission=True),
        )
        for invalid in (False, 0, 200 * 2**20, 200_000_000.0):
            with self.subTest(value=invalid), self.assertRaises(g.GuardError):
                g.Policy(sample(), 100.0, interactive_physical_ram_floor_bytes=invalid)

    def test_good_admission(self):
        self.assertIsNone(self.policy.check(sample(), 100.0, admission=True))

    def test_explicit_four_gib_ram_floor_preserves_hard_floor_and_other_guards(self):
        p = g.Policy(sample(), 100.0, physical_ram_floor_gib=4)
        self.assertIsNone(p.check(sample(available_ram=4.9 * g.GIB), 100.0))
        self.assertIn("RAM", p.check(sample(available_ram=3.99 * g.GIB), 100.0))
        self.assertIn(
            "RAM", p.check(sample(available_ram=7.9 * g.GIB), 100.0, admission=True)
        )
        self.assertIn("commit", p.check(sample(committed=43.1 * g.GIB), 100.0))
        self.assertIn("GPU", p.check(sample(gpu_dedicated=19.5 * g.GIB), 100.0))
        self.assertIn("shared", p.check(sample(gpu_shared=400 * 2**20), 100.0))
        for value in (0, 2, 6, 4.0, True):
            with self.subTest(value=value), self.assertRaises(g.GuardError):
                g.Policy(sample(), 100.0, physical_ram_floor_gib=value)
        p3 = g.Policy(sample(), 100.0, physical_ram_floor_gib=3)
        self.assertIsNone(p3.check(sample(available_ram=3.84 * g.GIB), 100.0))
        self.assertIn("RAM", p3.check(sample(available_ram=2.99 * g.GIB), 100.0))
        self.assertIn("commit", p3.check(sample(committed=43.1 * g.GIB), 100.0))

    def test_ram_early_stop_before_four_gib(self):
        self.assertIn(
            "RAM", self.policy.check(sample(available_ram=4.9 * g.GIB), 100.0)
        )

    def test_commit_early_stop_before_four_gib(self):
        self.assertIn(
            "commit", self.policy.check(sample(committed=43.1 * g.GIB), 100.0)
        )

    def test_floors_never_waived(self):
        for value in (0, 3.9 * g.GIB, 4 * g.GIB):
            self.assertIsNotNone(self.policy.check(sample(available_ram=value), 100.0))
            self.assertIsNotNone(
                self.policy.check(sample(committed=48 * g.GIB - value), 100.0)
            )

    def test_admission_requires_eight_gib(self):
        self.assertIsNotNone(
            self.policy.check(sample(available_ram=7.9 * g.GIB), 100.0, admission=True)
        )

    def test_missing_or_invalid_telemetry(self):
        for field in g.Policy.fields:
            for value in (None, float("nan"), float("inf"), -1):
                s = sample()
                s[field] = value
                with self.assertRaises(g.GuardError):
                    self.policy.check(s, 100.0)

    def test_stale(self):
        with self.assertRaises(g.GuardError):
            self.policy.check(sample(), 101.01)

    def test_event_telemetry_required(self):
        with self.assertRaises(g.GuardError):
            self.policy.check(sample(events_ok=False), 100.0)

    def test_new_whea_and_display_error(self):
        for provider, event in [
            ("Microsoft-Windows-WHEA-Logger", 1),
            ("Display", 4101),
            ("Other", 9),
        ]:
            self.assertIn(
                "error",
                self.policy.check(
                    sample(new_errors=[{"provider": provider, "id": event}]), 100.0
                ),
            )

    def test_immediate_shared_spill(self):
        self.assertIn(
            "shared", self.policy.check(sample(gpu_shared=400 * 2**20), 100.0)
        )

    def test_sustained_shared_growth(self):
        self.assertIsNone(self.policy.check(sample(gpu_shared=250 * 2**20), 100.0))
        self.assertIn(
            "shared", self.policy.check(sample(100.6, gpu_shared=250 * 2**20), 100.6)
        )

    def test_input_alone_is_not_diagnosed_as_paging(self):
        for t in (100.0, 103.0):
            self.assertIsNone(self.policy.check(sample(t, pages_input=9000), t))

    def test_confirmed_mapped_reads_below_six_gib_are_not_write_pressure(self):
        for t in (100.0, 103.0):
            self.assertIsNone(
                self.policy.check(
                    sample(t, pages_input=25000, available_ram=5.7 * g.GIB),
                    t,
                    mapped_file_reads=True,
                )
            )
        self.assertIn(
            "RAM",
            self.policy.check(
                sample(104.0, pages_input=25000, available_ram=4.9 * g.GIB),
                104.0,
                mapped_file_reads=True,
            ),
        )

    def test_mapped_mode_keeps_sustained_writes_and_unconfirmed_mode_unchanged(self):
        for mapped in (False, True):
            p = g.Policy(sample(), 100.0)
            self.assertIsNone(
                p.check(
                    sample(pages_input=3000, pages_output=300),
                    100.0,
                    mapped_file_reads=mapped,
                )
            )
            self.assertIn(
                "pressure",
                p.check(
                    sample(103.0, pages_input=3000, pages_output=300),
                    103.0,
                    mapped_file_reads=mapped,
                ),
            )
        p = g.Policy(sample(), 100.0)
        p.check(sample(pages_input=9000, available_ram=5.7 * g.GIB), 100.0)
        self.assertIn(
            "pressure",
            p.check(sample(103.0, pages_input=9000, available_ram=5.7 * g.GIB), 103.0),
        )

    def test_sustained_write_pressure(self):
        self.assertIsNone(
            self.policy.check(sample(pages_input=3000, pages_output=300), 100.0)
        )
        self.assertIn(
            "pressure",
            self.policy.check(sample(102.1, pages_input=3000, pages_output=300), 102.1),
        )

    def test_paging_resets(self):
        self.policy.check(sample(pages_input=3000, pages_output=300), 100.0)
        self.policy.check(sample(101.0), 101.0)
        self.assertIsNone(
            self.policy.check(sample(103.0, pages_input=3000, pages_output=300), 103.0)
        )

    def test_dedicated_headroom(self):
        self.assertIn(
            "GPU", self.policy.check(sample(gpu_dedicated=19.5 * g.GIB), 100.0)
        )

    def test_dedicated_reserve_can_be_disabled_without_disabling_other_stops(self):
        policy = g.Policy(sample(), 100.0, require_dedicated_vram_reserve=False)
        high_vram = dict(gpu_dedicated=19.5 * g.GIB)
        self.assertIsNone(policy.check(sample(**high_vram), 100.0, admission=True))
        self.assertIsNone(policy.check(sample(**high_vram), 100.0))
        self.assertIn(
            "RAM", policy.check(sample(available_ram=4 * g.GIB, **high_vram), 100.0)
        )
        self.assertIn(
            "shared", policy.check(sample(gpu_shared=400 * 2**20, **high_vram), 100.0)
        )

    def test_shared_growth_limit_can_be_disabled_without_disabling_ram_stop(self):
        policy = g.Policy(sample(), 100.0, limit_shared_gpu_growth=False)
        for now, shared in ((100.0, 250), (100.6, 250), (101.0, 400)):
            self.assertIsNone(policy.check(sample(now, gpu_shared=shared * 2**20), now))
        self.assertIn(
            "RAM",
            policy.check(
                sample(available_ram=4 * g.GIB, gpu_shared=400 * 2**20), 100.0
            ),
        )

    def test_startup_timeout(self):
        self.assertFalse(g.startup_expired(0, g.STARTUP_TIMEOUT - 0.01))
        self.assertTrue(g.startup_expired(0, g.STARTUP_TIMEOUT))


class PlanTests(unittest.TestCase):
    def test_mapped_read_classification_requires_family_requested_and_resolved_mode(
        self,
    ):
        plan = {
            "artifact_kind": "cybertiel-mtp-q4xl-v1",
            "argv": ["--load-mode", "mmap"],
        }
        self.assertTrue(g.mapped_read_evidence(plan, {"resolved_load_mode": "mmap"}))
        for candidate, observed in [
            ({}, "mmap"),
            (plan, None),
            ({**plan, "artifact_kind": "other"}, "mmap"),
            ({**plan, "argv": ["--load-mode", "none"]}, "mmap"),
        ]:
            self.assertFalse(
                g.mapped_read_evidence(candidate, {"resolved_load_mode": observed})
            )

    def setUp(self):
        self.profile = json.loads(g.PROFILE.read_text())

    def test_single_allocation_difference_and_unique_bindings(self):
        plan = g.build_plan(self.profile)
        args = plan["argv"]
        self.assertEqual(
            args[: len(self.profile["args"])], g.owned_profile(self.profile)["args"]
        )
        self.assertEqual(
            args[len(self.profile["args"]) :],
            [
                "--no-repack",
                "--host",
                "127.0.0.1",
                "--port",
                "19083",
                "--alias",
                g.ALIAS,
            ],
        )
        for key in ("--host", "--port", "--alias", "--no-repack"):
            self.assertEqual(args.count(key), 1)
        self.assertNotIn("--spec-draft-model", args)

    def test_context_quant_placement_precision_batch_protected(self):
        for key, value in [
            ("--ctx-size", "65536"),
            ("--n-gpu-layers", "99"),
            ("--cache-type-k", "q4_0"),
            ("--batch-size", "128"),
            ("--parallel", "2"),
            ("-m", "other.gguf"),
        ]:
            p = copy.deepcopy(self.profile)
            p["args"][p["args"].index(key) + 1] = value
            with self.assertRaises(g.GuardError):
                g.build_plan(p)

    def test_duplicate_alias_binding_or_mlock_rejected(self):
        for extra in [
            ["--host", "0.0.0.0"],
            ["--port", "8082"],
            ["-c", "4"],
            ["--load-mode", "mlock"],
            ["--no-repack"],
            ["--host=0.0.0.0"],
        ]:
            p = copy.deepcopy(self.profile)
            p["args"] += extra
            with self.assertRaises(g.GuardError):
                g.build_plan(p)

    def test_parser_records_raw_units_and_unknowns(self):
        self.assertIsNone(g.observe_allocations("loading model")["kv"])
        text = "load_tensors: CPU_Mapped model buffer size = 4200.00 MiB\nload_tensors: Vulkan0 model buffer size = 14000.00 MiB\nuse_mmap = true\nstaging buffer size = 32 MiB\nVulkan0 KV buffer size = 700 MiB\nVulkan0 compute buffer size = 80 MiB"
        out = g.observe_allocations(text)
        for key in (
            "resolved_load_mode",
            "cpu_model",
            "vulkan_model",
            "staging",
            "kv",
            "compute",
        ):
            self.assertTrue(out[key])

    def test_native_error_detected(self):
        self.assertTrue(
            g.observe_allocations("0.12 E ggml VK_ERROR_OUT_OF_DEVICE_MEMORY")[
                "native_errors"
            ]
        )

    def test_pid_identity_mismatch_refused(self):
        with patch.object(
            g,
            "identity",
            return_value={"pid": 1, "created": 3.0, "exe": "unknown", "argv": []},
        ):
            with self.assertRaises(g.GuardError):
                g.verify_identity({"pid": 1, "created": 2.0}, Mock(), "exe", [])


class RunnerMocks(unittest.TestCase):
    def perform(
        self,
        factory,
        retire_error=False,
        verify_error=False,
        missing_job=False,
        ready_action=None,
        extra_startup_reserve=True,
        plan=None,
        events=None,
        physical_ram_floor_gib=5,
        interactive_physical_ram_floor_bytes=None,
        interactive_commit_floor_bytes=None,
        interactive_policy=None,
        action_timeout=90,
        progress_callback=None,
        residency_callback=None,
        physical_residency_factory=None,
        at_health=None,
        before_health_log=b"",
        recipe_startup_cutoffs=None,
        comparison_saved_policy=None,
    ):
        events = [] if events is None else events
        owner = Mock()
        process = Mock(pid=12345)
        process.poll.return_value = None
        owner.contains.return_value = not missing_job
        owner.attach.side_effect = lambda p: events.append("attach")
        owner.retire.side_effect = (
            g.GuardError("retirement unknown")
            if retire_error
            else lambda p: events.append("retire")
        )
        fake_ps = Mock()
        fake_ps.resume.side_effect = lambda: events.append("resume")
        fake_ps.memory_info.return_value._asdict.return_value = {"rss": 123}
        identity = {"pid": 12345, "created": 1.0, "exe": g.EXE, "argv": []}
        http = Mock()
        http.getresponse.return_value.status = 200
        http.getresponse.return_value.read.return_value = b'{"status":"ok"}'

        def spawn(*a, **kw):
            events.append("spawn_suspended")
            self.assertTrue(kw["creationflags"] & 4)
            if before_health_log:
                kw["stderr"].write(before_health_log)
                kw["stderr"].flush()
            if at_health is not None:

                def read_health(size):
                    events.append("native_health")
                    at_health(owner, kw["stderr"])
                    return b'{"status":"ok"}'

                http.getresponse.return_value.read.side_effect = read_health
            return process

        temporary_root = Path(os.environ.get("STRATA_TEST_TMP", str(g.ROOT)))
        with tempfile.TemporaryDirectory(
            prefix="guard-fixture-", dir=temporary_root
        ) as tmp:
            with (
                patch.object(g, "identity", return_value=identity),
                patch.object(
                    g,
                    "verify_identity",
                    side_effect=g.GuardError("identity unknown")
                    if verify_error
                    else None,
                ),
                patch.object(g.psutil, "Process", return_value=fake_ps),
                patch.object(g.http.client, "HTTPConnection", return_value=http),
            ):
                report = g.run_guard(
                    plan or g.load_plan(),
                    Path(tmp),
                    factory,
                    lambda: owner,
                    spawn,
                    ready_action=ready_action,
                    extra_startup_reserve=extra_startup_reserve,
                    action_timeout=action_timeout,
                    physical_ram_floor_gib=physical_ram_floor_gib,
                    interactive_physical_ram_floor_bytes=interactive_physical_ram_floor_bytes,
                    interactive_commit_floor_bytes=interactive_commit_floor_bytes,
                    interactive_policy=interactive_policy,
                    progress_callback=progress_callback,
                    residency_callback=residency_callback,
                    physical_residency_factory=physical_residency_factory,
                    recipe_startup_cutoffs=recipe_startup_cutoffs,
                    comparison_saved_policy=comparison_saved_policy,
                )
            path = Path(tmp).resolve()
            self.assertTrue(path.is_relative_to(temporary_root.resolve()))
            self.assertTrue(
                all(
                    p.name in ("stdout.log", "stderr.log", "result.json")
                    for p in path.iterdir()
                )
            )
            removed_bytes = sum(p.stat().st_size for p in path.iterdir())
        self.assertFalse(path.exists())
        CLEANUP.append(
            {
                "path": str(path),
                "removed_bytes": removed_bytes,
                "regeneration": "test_qwen36_allocation_guard.py injected-process fixture",
                "inactive": True,
            }
        )
        return report, events, owner

    class Good:
        def sample(self):
            return sample(time.monotonic())

        def close(self):
            pass

    def test_fresh_recipe_headroom_required_before_ownership_and_again_before_resume(
        self,
    ):
        from interactive_guard_settings import defaults

        cutoffs = dict(available_ram_bytes=10 * g.GIB, commit_headroom_bytes=15 * g.GIB)
        for phase, failed_sample, reason in (
            (
                "Before ownership",
                dict(available_ram_bytes=9 * g.GIB),
                "physical RAM below",
            ),
            ("Before ownership", dict(at=0), "telemetry is stale"),
            (
                "Before resume",
                dict(commit_headroom_bytes=14 * g.GIB),
                "commit headroom below",
            ),
            ("Before resume", dict(query_seconds=2), "telemetry is stale"),
        ):
            with self.subTest(phase=phase, reason=reason):
                before_resume = phase == "Before resume"
                changes = iter(
                    [{}, failed_sample] if before_resume else [failed_sample]
                )

                def host_sample():
                    return dict(at=time.monotonic(), query_seconds=0, **cutoffs) | next(
                        changes
                    )

                with patch.object(
                    g, "host_memory_sample", side_effect=host_sample
                ) as host:
                    report, events, owner = self.perform(
                        self.Good,
                        plan=self.copied_plan(),
                        interactive_policy=defaults(),
                        action_timeout=None,
                        recipe_startup_cutoffs=cutoffs,
                    )
                self.assertIn(f"{phase}: ", report["reason"])
                self.assertIn(reason, report["reason"])
                self.assertEqual(report["recipe_startup_cutoffs"], cutoffs)
                self.assertEqual(report["status"], "stopped")
                self.assertEqual(host.call_count, 2 if before_resume else 1)
                if before_resume:
                    self.assertEqual(events, ["spawn_suspended", "attach", "retire"])
                    self.assertTrue(report["retired"])
                    owner.retire.assert_called_once()
                else:
                    self.assertEqual(events, [])
                    self.assertFalse(report["spawn_attempted"])
                    owner.close.assert_not_called()

    def test_recipe_cutoffs_do_not_lower_saved_admission_floors(self):
        from interactive_guard_settings import defaults

        cutoffs = dict(available_ram_bytes=2 * g.GIB, commit_headroom_bytes=2 * g.GIB)
        policy = dict(
            defaults(), ram_admission_bytes=4 * g.GIB, commit_admission_bytes=4 * g.GIB
        )
        for field, setting in zip(
            cutoffs, ("ram_admission_bytes", "commit_admission_bytes")
        ):
            with self.subTest(field=field):

                def host_sample():
                    return dict(
                        at=time.monotonic(),
                        query_seconds=0,
                        available_ram_bytes=4 * g.GIB,
                        commit_headroom_bytes=4 * g.GIB,
                    ) | {field: 3 * g.GIB}

                with patch.object(g, "host_memory_sample", side_effect=host_sample):
                    report, events, _ = self.perform(
                        self.Good,
                        plan=self.copied_plan(),
                        interactive_policy=policy,
                        action_timeout=None,
                        recipe_startup_cutoffs=cutoffs,
                    )
                self.assertEqual(events, [])
                self.assertEqual(
                    report["violation"],
                    dict(
                        setting=setting, observed_bytes=3 * g.GIB, limit_bytes=4 * g.GIB
                    ),
                )
                self.assertEqual(
                    report["physical_ram_early_stop_bytes"], policy["ram_stop_bytes"]
                )
                self.assertEqual(
                    report["commit_early_stop_bytes"], policy["commit_stop_bytes"]
                )

    def test_physical_adapter_is_owned_before_resume_reports_verified_control_and_closes_after_retirement(
        self,
    ):
        from interactive_guard_settings import defaults

        events = []
        control = Mock()
        control.observe.return_value = {
            "effective_maximum_working_set_bytes": 2**30,
            "target_free_ram_bytes": 2 * 2**30,
        }
        control.prepare_start.side_effect = lambda *args: (
            events.append("startup_bound") or control.observe.return_value
        )
        control.close.side_effect = lambda: events.append("control_closed")

        def factory(plan, policy, process, verify):
            verify()
            events.append("control_created")
            return control

        report, events, _ = self.perform(
            self.Good,
            events=events,
            interactive_policy=defaults(),
            action_timeout=None,
            physical_residency_factory=factory,
        )
        self.assertEqual(report["status"], "ready_no_inference")
        self.assertLess(events.index("attach"), events.index("control_created"))
        self.assertLess(events.index("control_created"), events.index("resume"))
        self.assertLess(events.index("startup_bound"), events.index("resume"))
        control.mark_ready.assert_called_once()
        self.assertLess(events.index("retire"), events.index("control_closed"))
        self.assertIn("1024 MiB", report["residency"]["message"])
        self.assertEqual(
            report["physical_residency"]["target_free_ram_bytes"], 2 * 2**30
        )

    @staticmethod
    def copied_plan():
        from allocation_adapters import (
            COPIED_RESIDENCY_ADAPTER,
            CopiedWeights,
            prepare_interactive_allocation,
        )

        return prepare_interactive_allocation(
            {
                "exe": g.EXE,
                "argv": ["--load-mode", "none"],
                "allocation_capabilities": {
                    "adapter": CopiedWeights.id,
                    "interactive_default": "copied",
                    "physical_residency_adapter": COPIED_RESIDENCY_ADAPTER,
                },
            }
        )

    def test_copied_control_attaches_after_health_even_if_log_arrives_during_poll(self):
        from interactive_guard_settings import defaults
        import physical_residency as physical

        events = []
        control = Mock()
        control.snapshot.return_value = {
            "state": "os_default",
            "effective_maximum_working_set_bytes": None,
            "target_free_ram_bytes": 2 * g.GIB,
        }
        control.close.side_effect = lambda: events.append("closed")

        def ready_factory(process, policy, verify):
            verify()
            events.append("control_created")
            return control

        def at_health(owner, stderr):
            stderr.write(
                b"0.00.350.525 I load_tensors: loading model tensors, this can take a while... (load_mode = none)\r\n"
            )
            stderr.flush()

        def progress(value):
            if value["phase"] == "ready":
                events.append("published_ready")

        startup = Mock()
        cutoffs = dict(available_ram_bytes=10 * g.GIB, commit_headroom_bytes=15 * g.GIB)
        with (
            patch.object(
                physical, "ReadyCopiedWorkingSetControl", side_effect=ready_factory
            ) as attach,
            patch.object(
                g,
                "host_memory_sample",
                side_effect=lambda: dict(
                    at=time.monotonic(), query_seconds=0, **cutoffs
                ),
            ) as host,
        ):
            report, events, _ = self.perform(
                self.Good,
                plan=self.copied_plan(),
                events=events,
                interactive_policy=defaults(),
                action_timeout=None,
                at_health=at_health,
                progress_callback=progress,
                physical_residency_factory=startup,
                recipe_startup_cutoffs=cutoffs,
            )
        self.assertEqual(report["status"], "ready_no_inference")
        self.assertEqual(host.call_count, 2)
        self.assertEqual(
            events,
            [
                "spawn_suspended",
                "attach",
                "resume",
                "native_health",
                "control_created",
                "published_ready",
                "retire",
                "closed",
            ],
        )
        attach.assert_called_once()
        startup.assert_not_called()
        control.prepare_start.assert_not_called()
        self.assertEqual(
            report["residency"]["physical_residency"]["state"], "os_default"
        )
        self.assertNotIn("paging_classification", report)
        self.assertTrue(report["allocations"]["copied_loader_confirmed"])

    COPIED_LOADER_LINE = (
        b"load_tensors: loading model tensors, this can take a while..."
        b" (load_mode = none)\n"
    )

    def test_copied_control_remembers_early_confirmation_only_for_that_load(self):
        from interactive_guard_settings import defaults
        import physical_residency as physical

        control = Mock()
        control.snapshot.return_value = {
            "state": "os_default",
            "effective_maximum_working_set_bytes": None,
            "target_free_ram_bytes": 2 * g.GIB,
        }
        events = []
        plan = self.copied_plan()
        with patch.object(
            physical, "ReadyCopiedWorkingSetControl", return_value=control
        ) as attach:
            report, _, _ = self.perform(
                self.Good,
                plan=plan,
                events=events,
                interactive_policy=defaults(),
                action_timeout=None,
                before_health_log=self.COPIED_LOADER_LINE,
                at_health=lambda *_: None,
                progress_callback=lambda value: events.append(value["phase"]),
            )
            self.assertEqual(
                report["status"], "ready_no_inference", report.get("reason")
            )
            self.assertLess(events.index("weights"), events.index("native_health"))
            self.assertEqual(
                report["log_observation"]["bytes_read"], len(self.COPIED_LOADER_LINE)
            )
            self.assertTrue(report["allocations"]["copied_loader_confirmed"])
            attach.assert_called_once()
            attach.reset_mock()

            fresh, _, _ = self.perform(
                self.Good, plan=plan, interactive_policy=defaults(), action_timeout=None
            )
            attach.assert_not_called()
        self.assertEqual(fresh["status"], "ready_no_inference", fresh.get("reason"))
        self.assertFalse(fresh["allocations"]["copied_loader_confirmed"])
        self.assertEqual(
            fresh["physical_residency"]["reason"], "native_copy_mode_unconfirmed"
        )

    def test_copied_control_stays_off_when_loader_records_conflict(self):
        from interactive_guard_settings import defaults
        import physical_residency as physical

        copied = self.COPIED_LOADER_LINE
        mapped = copied.replace(b"load_mode = none", b"load_mode = mmap")
        for scenario, before, during in (
            ("mapped at health", copied, mapped),
            ("copied at health", mapped, copied),
            ("conflict and copy in one read", mapped + copied, b""),
        ):
            with (
                self.subTest(scenario=scenario),
                patch.object(
                    physical,
                    "create_ready_physical_residency",
                    side_effect=AssertionError(
                        "Unexpected copied working-set attachment"
                    ),
                ) as attach,
            ):

                def at_health(owner, stderr):
                    stderr.write(during)
                    stderr.flush()

                report, _, _ = self.perform(
                    self.Good,
                    plan=self.copied_plan(),
                    interactive_policy=defaults(),
                    action_timeout=None,
                    before_health_log=before,
                    at_health=at_health,
                )
                attach.assert_not_called()
                self.assertEqual(report["status"], "ready_no_inference")
                self.assertFalse(report["allocations"]["copied_loader_confirmed"])
                self.assertEqual(
                    report["physical_residency"]["reason"],
                    "native_copy_mode_unconfirmed",
                )

    def test_copied_control_does_not_swallow_ownership_failure_after_health(self):
        from interactive_guard_settings import defaults
        import physical_residency as physical

        def at_health(owner, stderr):
            stderr.write(
                b"load_tensors: loading model tensors, this can take a while... (load_mode = none)\n"
            )
            stderr.flush()
            owner.contains.side_effect = OSError("Job membership could not be verified")

        milestones = []
        with patch.object(physical, "create_ready_physical_residency") as attach:
            report, events, owner = self.perform(
                self.Good,
                plan=self.copied_plan(),
                interactive_policy=defaults(),
                action_timeout=None,
                at_health=at_health,
                progress_callback=milestones.append,
            )
        self.assertEqual(report["status"], "stopped")
        self.assertEqual(report["reason"], "Job membership could not be verified")
        self.assertNotIn("ready", [value["phase"] for value in milestones])
        self.assertEqual(events.count("native_health"), 1)
        self.assertTrue(report["retired"])
        owner.retire.assert_called_once()
        attach.assert_not_called()

    def test_unconfirmed_or_ordinary_copy_continues_without_control(self):
        from interactive_guard_settings import defaults
        import physical_residency as physical

        ordinary = {"exe": g.EXE, "argv": ["--load-mode", "none"]}
        for plan, evidence, observed in (
            (self.copied_plan(), b"", None),
            (
                self.copied_plan(),
                b"use_mmap = false\n",
                "mmap_disabled_other_mode_unknown",
            ),
            (self.copied_plan(), b"unrelated config: load_mode = none\n", "none"),
            (
                self.copied_plan(),
                b"load_tensors: loading model tensors (load_mode = none)\n",
                "none",
            ),
            (
                self.copied_plan(),
                b"load_tensors: loading model tensors, this can take a while... (load_mode = none) example\n",
                "none",
            ),
            (
                ordinary,
                b"load_tensors: loading model tensors, this can take a while... (load_mode = none)\n",
                "none",
            ),
        ):
            with (
                self.subTest(evidence=evidence),
                patch.object(physical, "create_ready_physical_residency") as attach,
            ):

                def at_health(owner, stderr):
                    stderr.write(evidence)
                    stderr.flush()

                feedback = []
                report, events, _ = self.perform(
                    self.Good,
                    plan=plan,
                    interactive_policy=defaults(),
                    action_timeout=None,
                    at_health=at_health,
                    residency_callback=feedback.append,
                )
                self.assertEqual(report["status"], "ready_no_inference")
                self.assertEqual(events.count("native_health"), 1)
                self.assertTrue(report["retired"])
                attach.assert_not_called()
                if plan is ordinary:
                    self.assertNotIn("physical_residency", report)
                else:
                    control = feedback[-1]["physical_residency"]
                    self.assertEqual(control, report["physical_residency"])
                    self.assertFalse(control["supported"])
                    self.assertFalse(control["active"])
                    self.assertEqual(control["reason"], "native_copy_mode_unconfirmed")
                    self.assertEqual(control["observed_load_mode"], observed)

    def test_physical_control_error_is_visible_and_emergency_admission_still_prevents_spawn(
        self,
    ):
        from interactive_guard_settings import defaults

        control = Mock()
        control.prepare_start.return_value = {}
        control.observe.side_effect = OSError("OS residency readback failed")
        factory = Mock(return_value=control)
        report, _, owner = self.perform(
            self.Good,
            interactive_policy=defaults(),
            action_timeout=None,
            physical_residency_factory=factory,
        )
        self.assertIn("readback failed", report["reason"])
        self.assertTrue(report["retired"])
        control.close.assert_called_once()

        class Emergency(self.Good):
            def sample(self):
                return sample(time.monotonic(), available_ram=95903744)

        factory.reset_mock()
        report, _, _ = self.perform(
            Emergency,
            interactive_policy=defaults(),
            action_timeout=None,
            physical_residency_factory=factory,
        )
        self.assertFalse(report["spawn_attempted"])
        factory.assert_not_called()

    def test_startup_readback_failure_retires_without_resuming(self):
        from interactive_guard_settings import defaults

        control = Mock()
        control.prepare_start.side_effect = OSError(
            "Initial working-set readback failed"
        )
        report, events, _ = self.perform(
            self.Good,
            interactive_policy=defaults(),
            action_timeout=None,
            physical_residency_factory=Mock(return_value=control),
        )
        self.assertNotIn("resume", events)
        self.assertTrue(report["retired"])
        self.assertIn("Initial working-set readback failed", report["reason"])
        control.close.assert_called_once()

    def test_transient_startup_pressure_settles_before_any_owned_backend_spawns(self):
        from interactive_guard_settings import defaults
        from physical_residency import OwnedWorkingSetControl

        start = time.monotonic()
        events = []

        class Telemetry(self.Good):
            def sample(self):
                return sample(
                    time.monotonic(),
                    available_ram=900 * 2**20
                    if time.monotonic() - start < 0.05
                    else 3 * g.GIB,
                )

        plan = g.load_plan()
        plan.update(
            allocation_capabilities={
                "physical_residency_adapter": OwnedWorkingSetControl.id
            },
            allocation_policy={"effective_mode": "mmap"},
        )
        control = Mock()
        control.prepare_start.return_value = {}
        control.observe.return_value = {
            "effective_maximum_working_set_bytes": g.GIB,
            "target_free_ram_bytes": 2 * g.GIB,
        }
        with patch.object(g, "INTERVAL", 0.01):
            report, events, _ = self.perform(
                Telemetry,
                events=events,
                plan=plan,
                interactive_policy={
                    **defaults(),
                    "pressure_settle_seconds": 0.25,
                    "pressure_wait_seconds": 1.0,
                },
                action_timeout=None,
                physical_residency_factory=Mock(return_value=control),
            )
        self.assertEqual(report["startup_residency"]["state"], "settled")
        self.assertGreaterEqual(time.monotonic() - start, 0.25)
        self.assertEqual(report["status"], "ready_no_inference")

    def test_live_feedback_does_not_retire_engine_until_the_owned_action_finishes(self):
        import threading
        from interactive_guard_settings import defaults

        shifted = threading.Event()
        settled = threading.Event()

        class Telemetry:
            def sample(self):
                return sample(
                    time.monotonic(),
                    gpu_shared=(400 if shifted.is_set() else 100) * 2**20,
                )

            def close(self):
                pass

        def action():
            shifted.set()
            if not settled.wait(3):
                raise RuntimeError("Synthetic feedback never settled")
            return {"original_action_finished": True}

        def feedback(value):
            if value and value["learned_shared_references"]:
                settled.set()

        with patch.object(g, "INTERVAL", 0.01):
            report, events, owner = self.perform(
                Telemetry,
                ready_action=action,
                action_timeout=None,
                interactive_policy={**defaults(), "pressure_settle_seconds": 0.25},
                residency_callback=feedback,
            )
        self.assertEqual(report["status"], "bounded_inference_completed")
        self.assertNotIn("reason", report)
        self.assertTrue(report["action"]["result"]["original_action_finished"])
        self.assertEqual(report["residency"]["learned_shared_references"], 1)
        self.assertTrue(report["residency"]["accepting_requests"])
        self.assertEqual(report["log_observation"]["mode"], "incremental")
        self.assertEqual(events[-1], "retire")
        owner.retire.assert_called_once()

    def test_progress_is_native_milestones_and_health_not_elapsed_percent(self):
        milestones = []
        report, _, _ = self.perform(self.Good, progress_callback=milestones.append)
        self.assertEqual(milestones[0]["phase"], "telemetry")
        self.assertEqual(
            milestones[-1],
            dict(
                phase="ready", label="Model ready", fraction=1.0, source="native_health"
            ),
        )
        self.assertTrue(all(value["fraction"] is None for value in milestones[:-1]))
        for text, phase in [
            ("load_tensors: loading model tensors", "weights"),
            ("llama_kv_cache: Vulkan0 KV buffer", "context"),
            ("clip_model_loader: loading", "vision"),
            ("common_init: warming up the model", "warmup"),
        ]:
            observed = g.observe_load_progress(text)
            self.assertEqual(observed["phase"], phase)
            self.assertIsNone(observed["fraction"])

    def test_interactive_storage_warning_is_preserved_without_retiring_healthy_model(
        self,
    ):
        from interactive_guard_settings import defaults

        event = dict(provider="Volsnap", id=25, level=2, record=193682)

        class StorageWarning(self.Good):
            def sample(self):
                return sample(time.monotonic(), new_errors=[event])

        report, _, _ = self.perform(
            StorageWarning, interactive_policy=defaults(), action_timeout=None
        )
        self.assertEqual(report["status"], "ready_no_inference")
        self.assertEqual(report["nonfatal_events"], [event])
        self.assertTrue(report["retired"])

    def test_interactive_cutoff_reaches_foreground_and_sampler_without_a_hidden_five_gib_stop(
        self,
    ):
        class OneGiB(self.Good):
            def sample(self):
                return sample(time.monotonic(), available_ram=g.GIB)

        report, events, _ = self.perform(
            OneGiB,
            interactive_physical_ram_floor_bytes=200_000_000,
            action_timeout=None,
        )
        self.assertEqual(report["status"], "ready_no_inference")
        self.assertTrue(report["retired"])
        self.assertEqual(events, ["spawn_suspended", "attach", "resume", "retire"])
        self.assertEqual(report["physical_ram_early_stop_bytes"], 200_000_000)

        class FallsBelowCutoff(self.Good):
            def __init__(self):
                self.count = 0

            def sample(self):
                self.count += 1
                return sample(
                    time.monotonic(),
                    available_ram=g.GIB if self.count <= 2 else 199_999_999,
                )

        report, events, _ = self.perform(
            FallsBelowCutoff,
            interactive_physical_ram_floor_bytes=200_000_000,
            action_timeout=None,
        )
        self.assertIn("resume", events)
        self.assertTrue(report["retired"])
        self.assertIn("RAM", report["reason"])
        self.assertEqual(report["abort_sample"]["available_ram"], 199_999_999)

    def test_interactive_ram_override_cannot_enter_a_bounded_benchmark(self):
        with self.assertRaisesRegex(
            g.GuardError, "cannot override a bounded benchmark"
        ):
            g.run_guard(
                {}, Path("unused"), interactive_physical_ram_floor_bytes=200_000_000
            )
        for plan, timeout in (({}, 90), ({"benchmark_guard": {}}, None)):
            with self.assertRaisesRegex(
                g.GuardError, "cannot override a bounded benchmark"
            ):
                g.run_guard(
                    plan,
                    Path("unused"),
                    action_timeout=timeout,
                    interactive_physical_ram_floor_bytes=200_000_000,
                    interactive_commit_floor_bytes=200_000_000,
                )

    def test_interactive_commit_override_reaches_both_policies_and_still_retires_at_cutoff(
        self,
    ):
        class OneGiBCommit(self.Good):
            def sample(self):
                return sample(time.monotonic(), committed=47 * g.GIB)

        options = dict(
            interactive_physical_ram_floor_bytes=200_000_000,
            interactive_commit_floor_bytes=200_000_000,
            action_timeout=None,
        )
        report, events, _ = self.perform(OneGiBCommit, **options)
        self.assertEqual(report["status"], "ready_no_inference")
        self.assertEqual(events, ["spawn_suspended", "attach", "resume", "retire"])
        self.assertEqual(report["commit_early_stop_bytes"], 200_000_000)
        self.assertEqual(report["startup_commit_admission_bytes"], 200_000_000)

        class FallsBelowCutoff(self.Good):
            def __init__(self):
                self.count = 0

            def sample(self):
                self.count += 1
                return sample(
                    time.monotonic(),
                    committed=48 * g.GIB - (g.GIB if self.count <= 2 else 199_999_999),
                )

        report, events, _ = self.perform(FallsBelowCutoff, **options)
        self.assertIn("resume", events)
        self.assertTrue(report["retired"])
        self.assertTrue(report["telemetry_worker_retired"])
        self.assertIn("commit", report["reason"])
        self.assertEqual(
            report["abort_sample"]["commit_limit"]
            - report["abort_sample"]["committed"],
            199_999_999,
        )

    def test_configured_interactive_values_reach_sampler_and_foreground(self):
        from interactive_guard_settings import defaults

        policy = {
            **defaults(),
            "ram_admission_bytes": 600_000_000,
            "ram_stop_bytes": 300_000_000,
            "commit_admission_bytes": 700_000_000,
            "commit_stop_bytes": 400_000_000,
        }

        class Above(self.Good):
            def sample(self):
                return sample(
                    time.monotonic(),
                    available_ram=800_000_000,
                    committed=48 * g.GIB - 900_000_000,
                )

        report, events, _ = self.perform(
            Above, interactive_policy=policy, action_timeout=None
        )
        self.assertEqual(report["status"], "ready_no_inference")
        self.assertIn("resume", events)
        self.assertEqual(report["physical_ram_early_stop_bytes"], 300_000_000)
        self.assertEqual(report["commit_early_stop_bytes"], 400_000_000)

        class BelowAdmission(self.Good):
            def sample(self):
                return sample(time.monotonic(), available_ram=500_000_000)

        report, events, _ = self.perform(
            BelowAdmission, interactive_policy=policy, action_timeout=None
        )
        self.assertFalse(report["spawn_attempted"])
        self.assertEqual(report["violation"]["setting"], "ram_admission_bytes")
        self.assertEqual(report["violation"]["limit_bytes"], 600_000_000)
        with self.assertRaises(g.GuardError):
            g.run_guard({}, Path("unused"), interactive_policy=policy)

    def test_explicit_ram_floor_reaches_both_runner_policies_without_changing_default(
        self,
    ):
        class BelowFive(self.Good):
            def sample(self):
                return sample(time.monotonic(), available_ram=4.9 * g.GIB)

        default, _, _ = self.perform(BelowFive, extra_startup_reserve=False)
        self.assertFalse(default["spawn_attempted"])
        revised, _, _ = self.perform(
            BelowFive, extra_startup_reserve=False, physical_ram_floor_gib=4
        )
        self.assertEqual(revised["status"], "ready_no_inference")
        self.assertTrue(revised["retired"])
        self.assertTrue(revised["telemetry_worker_retired"])
        self.assertEqual(revised["physical_ram_early_stop_gib"], 4)

    def test_interactive_without_extra_reserve_keeps_live_floor(self):
        class SixGiB(self.Good):
            def sample(self):
                return sample(time.monotonic(), available_ram=6 * g.GIB)

        r, e, o = self.perform(SixGiB, extra_startup_reserve=False)
        self.assertEqual(r["status"], "ready_no_inference")
        self.assertTrue(r["retired"])
        r, e, o = self.perform(self.Low, extra_startup_reserve=False)
        self.assertFalse(r["spawn_attempted"])

    class Bad:
        def sample(self):
            raise g.GuardError("telemetry unavailable")

        def close(self):
            pass

    class Low:
        def sample(self):
            return sample(time.monotonic(), available_ram=4 * g.GIB)

        def close(self):
            pass

    class ThenLow:
        def __init__(self):
            self.count = 0

        def sample(self):
            self.count += 1
            return sample(
                time.monotonic(), available_ram=(12 if self.count <= 2 else 4.9) * g.GIB
            )

        def close(self):
            pass

    class ThenUnavailable:
        def __init__(self):
            self.count = 0

        def sample(self):
            self.count += 1
            if self.count > 2:
                raise g.GuardError("Telemetry failed after admission")
            return sample(time.monotonic())

        def close(self):
            pass

    class ThenBlocked:
        def __init__(self):
            self.count = 0

        def sample(self):
            self.count += 1
            if self.count > 2:
                time.sleep(0.2)
            return sample(time.monotonic())

        def close(self):
            pass

    def test_no_process_on_missing_telemetry(self):
        r, e, o = self.perform(self.Bad)
        self.assertEqual(e, [])
        self.assertIn("telemetry", r["reason"])
        o.attach.assert_not_called()

    def test_no_process_on_bad_admission(self):
        r, e, o = self.perform(self.Low)
        self.assertEqual(e, [])
        o.attach.assert_not_called()

    def test_comparison_guard_stops_each_position_on_either_policy(self):
        from interactive_guard_settings import defaults, resolve

        for index, arm in enumerate("BAAB", 1):
            for expected, available, cutoff in (
                ("strict", 7 * g.GIB, 200_000_000),
                ("saved", 9 * g.GIB, 10 * g.GIB),
            ):
                with self.subTest(position=index, arm=arm, guard=expected):

                    class Telemetry(self.Good):
                        def sample(self):
                            return sample(time.monotonic(), available_ram=available)

                    settings = resolve(defaults(), True, True)
                    settings["ram_admission_bytes"] = cutoff
                    action = Mock()
                    report, events, owner = self.perform(
                        Telemetry, ready_action=action, comparison_saved_policy=settings
                    )
                    self.assertEqual(
                        set(report["comparison_guard_refusals"]), {expected}
                    )
                    self.assertFalse(report["spawn_attempted"])
                    self.assertEqual(events, [])
                    action.assert_not_called()
                    owner.attach.assert_not_called()

    def test_normal_eight_gib_startup_admission_remains(self):
        class BelowAdmission(self.Good):
            def sample(self):
                return sample(time.monotonic(), available_ram=7.9 * g.GIB)

        r, e, o = self.perform(BelowAdmission)
        self.assertFalse(r["spawn_attempted"])
        self.assertEqual(e, [])
        self.assertIn("physical RAM admission", r["reason"])
        o.attach.assert_not_called()

    def test_suspended_attach_then_resume_and_retire(self):
        r, e, o = self.perform(self.Good)
        self.assertEqual(e, ["spawn_suspended", "attach", "resume", "retire"])
        self.assertTrue(r["retired"])
        self.assertEqual(r["status"], "ready_no_inference")

    def test_ownership_failure_never_resumes(self):
        r, e, o = self.perform(self.Good, verify_error=True)
        self.assertNotIn("resume", e)
        self.assertTrue(r["retired"])

    def test_failed_retirement_is_reported(self):
        r, e, o = self.perform(self.Good, retire_error=True)
        self.assertFalse(r["retired"])
        self.assertIn("retirement_error", r)

    def test_late_low_ram_retires_after_resume(self):
        r, e, o = self.perform(self.ThenLow)
        self.assertIn("resume", e)
        self.assertTrue(r["retired"])
        self.assertIn("RAM", r["reason"])
        self.assertLess(r["abort_sample"]["available_ram"], 5 * g.GIB)
        self.assertIn(r["abort_sample"], r["samples"])
        self.assertEqual(
            r["host_extrema"]["min_available_ram"], r["abort_sample"]["available_ram"]
        )

    def test_late_missing_telemetry_retires(self):
        r, e, o = self.perform(self.ThenUnavailable)
        self.assertIn("resume", e)
        self.assertTrue(r["retired"])
        self.assertEqual(r["status"], "stopped")

    def test_watchdog_on_blocked_sampler_retires(self):
        with patch.object(g, "MAX_AGE", 0.1), patch.object(g, "INTERVAL", 0.01):
            r, e, o = self.perform(self.ThenBlocked)
        self.assertTrue(r["retired"])
        self.assertIn("watchdog", r["reason"])

    def test_slow_sensor_initialization_precedes_any_model_spawn(self):
        class SlowStart(self.Good):
            def __init__(self):
                time.sleep(0.15)

        with (
            patch.object(g, "MAX_AGE", 0.05),
            patch.object(g, "INTERVAL", 0.01),
            patch.object(g, "INITIAL_TELEMETRY_TIMEOUT", 1.0),
        ):
            r, e, o = self.perform(SlowStart)
        self.assertTrue(r["retired"])
        self.assertEqual(r["status"], "ready_no_inference")
        self.assertEqual(e, ["spawn_suspended", "attach", "resume", "retire"])

    def test_initialization_wait_does_not_admit_a_stale_sample(self):
        class Stale(self.Good):
            def sample(self):
                return sample(time.monotonic() - 10.0)

        r, e, o = self.perform(Stale)
        self.assertFalse(r["spawn_attempted"])
        self.assertEqual(e, [])

    def test_actual_timeout_path_retires(self):
        with patch.object(g, "STARTUP_TIMEOUT", 0):
            r, e, o = self.perform(self.Good)
        self.assertTrue(r["retired"])
        self.assertIn("startup timeout", r["reason"])

    def test_missing_job_membership_never_resumes(self):
        r, e, o = self.perform(self.Good, missing_job=True)
        self.assertNotIn("resume", e)
        self.assertTrue(r["retired"])

    def test_bounded_action_result(self):
        r, e, o = self.perform(
            self.Good, ready_action=lambda: {"mock_generation": True}
        )
        self.assertEqual(r["status"], "bounded_inference_completed")
        self.assertTrue(r["retired"])
        self.assertTrue(r["action_worker_retired"])

    def test_guard_remains_active_during_action(self):
        class AfterReady(self.Good):
            def __init__(self):
                self.count = 0

            def sample(self):
                self.count += 1
                return sample(
                    time.monotonic(),
                    available_ram=(12 if self.count <= 3 else 4.9) * g.GIB,
                )

        r, e, o = self.perform(AfterReady, ready_action=lambda: time.sleep(0.6))
        self.assertEqual(r["status"], "stopped")
        self.assertIn("RAM", r["reason"])
        self.assertTrue(r["retired"])

    def test_comparison_guard_retires_on_either_running_refusal(self):
        from interactive_guard_settings import defaults, resolve

        for expected, available, cutoff in (
            ("strict", 4 * g.GIB, 200_000_000),
            ("saved", 9 * g.GIB, 10 * g.GIB),
        ):
            with self.subTest(guard=expected):

                class AfterReady(self.Good):
                    def __init__(self):
                        self.count = 0

                    def sample(self):
                        self.count += 1
                        return sample(
                            time.monotonic(),
                            available_ram=12 * g.GIB if self.count <= 3 else available,
                        )

                settings = resolve(defaults(), True, True)
                settings["ram_stop_bytes"] = cutoff
                settings["ram_admission_bytes"] = cutoff
                report, events, _ = self.perform(
                    AfterReady,
                    ready_action=lambda: time.sleep(0.6),
                    comparison_saved_policy=settings,
                )
                self.assertEqual(set(report["comparison_guard_refusals"]), {expected})
                self.assertEqual(report["status"], "stopped")
                self.assertIn("resume", events)
                self.assertTrue(report["retired"])
                self.assertTrue(report["telemetry_worker_retired"])


class EventCursorTests(unittest.TestCase):
    def test_service_summary_extracts_only_the_reviewed_nonsecret_fields(self):
        xml = """<Event xmlns="http://schemas.microsoft.com/win/2004/08/events/event"><System>
        <Provider Name="Service Control Manager"/><EventID>7023</EventID><Level>2</Level>
        <EventRecordID>193690</EventRecordID></System><EventData><Data Name="param1">vgc</Data>
        <Data Name="param2">%%1</Data><Data Name="other">private value</Data></EventData></Event>"""
        event = g.system_event_summary(g.ET.fromstring(xml))
        self.assertEqual(
            event,
            dict(
                provider="Service Control Manager",
                id=7023,
                level=2,
                record=193690,
                service="vgc",
                service_error="%%1",
            ),
        )
        self.assertNotIn(
            "service",
            g.system_event_summary(
                g.ET.fromstring(xml.replace("vgc", "another-service"))
            ),
        )

    def reader(self, rows):
        r = g.WindowsEvents.__new__(g.WindowsEvents)
        r.cursor = 100
        r.query = Mock(return_value=rows)
        return r

    def test_tail_advances_benign_and_detects_errors(self):
        r = self.reader(
            [
                {"record": 103, "level": 4, "provider": "normal", "id": 1},
                {"record": 102, "level": 2, "provider": "fault", "id": 7},
                {
                    "record": 101,
                    "level": 3,
                    "provider": "Microsoft-Windows-WHEA-Logger",
                    "id": 19,
                },
                {"record": 100, "level": 2, "provider": "old", "id": 1},
            ]
        )
        self.assertEqual([x["record"] for x in r.read()], [102, 101])
        self.assertEqual(r.cursor, 103)
        self.assertEqual(
            r.query.call_args_list,
            [unittest.mock.call("*", limit=1), unittest.mock.call("*", limit=64)],
        )

    def test_unchanged_event_cursor_does_not_render_a_full_tail(self):
        r = self.reader([{"record": 100, "level": 4, "provider": "normal", "id": 1}])
        self.assertEqual(r.read(), [])
        r.query.assert_called_once_with("*", limit=1)

    def test_backlog_is_not_silently_skipped(self):
        r = self.reader([{"record": 101, "level": 4, "provider": "normal", "id": 1}])
        with self.assertRaisesRegex(g.GuardError, "backlog"):
            r.read()

    def test_cleared_log_fails_closed(self):
        r = self.reader([{"record": 1, "level": 4, "provider": "normal", "id": 1}])
        with self.assertRaisesRegex(g.GuardError, "lost/reset"):
            r.read()


class NativeSampleTimingTests(unittest.TestCase):
    def test_slow_event_query_precedes_fresh_memory_collection_without_extending_max_age(
        self,
    ):
        reader = g.NativeTelemetry.__new__(g.NativeTelemetry)
        reader.gpu = SimpleNamespace(
            total=20 * g.GIB, name=lambda: "AMD Radeon RX 7900 XT"
        )
        reader.pdh = Mock()
        reader.query = object()
        reader.events = Mock()
        now = [100.0]

        def events():
            now[0] += 1.25
            return []

        reader.events.read.side_effect = events
        values = sample()
        reader.counters = {
            k: k
            for k in values
            if k not in ("at", "events_ok", "new_errors", "gpu_total")
        }

        def format_value(counter, flags, unused, pointer):
            value = ctypes.cast(
                pointer, ctypes.POINTER(g.NativeTelemetry.Value)
            ).contents
            value.status = 0
            value.value = values[counter]
            return 0

        reader.pdh.PdhCollectQueryData.return_value = 0
        reader.pdh.PdhGetFormattedCounterValue.side_effect = format_value
        with patch.object(g.time, "monotonic", side_effect=lambda: now[0]):
            observed = reader.sample()
        self.assertEqual(observed["at"], 101.25)
        self.assertIsNone(g.Policy(observed, now[0]).check(observed, now[0]))
        with self.assertRaisesRegex(g.GuardError, "Stale/future"):
            g.Policy.validate(observed, now[0] + g.MAX_AGE + 0.01)


@unittest.skipUnless(os.name == "nt", "Windows preflight mocks")
class PreflightMocks(unittest.TestCase):
    def test_existing_inference_preserved(self):
        p = SimpleNamespace(info={"name": "llama-server.exe", "cmdline": ["existing"]})
        with patch.object(g.psutil, "process_iter", return_value=[p]):
            with self.assertRaisesRegex(g.GuardError, "Existing model"):
                g.preflight(g.load_plan())

    def test_unknown_python_identity_refused(self):
        p = SimpleNamespace(info={"name": "python.exe", "cmdline": None})
        with patch.object(g.psutil, "process_iter", return_value=[p]):
            with self.assertRaisesRegex(g.GuardError, "identity unavailable"):
                g.preflight(g.load_plan())

    def test_listener_on_other_address_preserved(self):
        listener = SimpleNamespace(
            status=g.psutil.CONN_LISTEN,
            laddr=SimpleNamespace(port=8082, ip="192.168.0.13"),
        )
        with (
            patch.object(g.psutil, "process_iter", return_value=[]),
            patch.object(g.psutil, "net_connections", return_value=[listener]),
        ):
            with self.assertRaisesRegex(g.GuardError, "Existing listener"):
                g.preflight(g.load_plan())

    def test_lmstudio_unknown_residency_refused_without_cli(self):
        p = SimpleNamespace(info={"name": "LM Studio.exe", "cmdline": []})
        with (
            patch.object(g.psutil, "process_iter", return_value=[p]),
            patch.object(
                g.http.client, "HTTPConnection", side_effect=OSError("unavailable")
            ),
            patch.object(g.subprocess, "run") as run,
        ):
            with self.assertRaisesRegex(g.GuardError, "residency unknown"):
                g.preflight(g.load_plan())
            run.assert_not_called()

    def test_lmstudio_malformed_residency_refused(self):
        p = SimpleNamespace(info={"name": "LM Studio.exe", "cmdline": []})
        conn = Mock()
        conn.getresponse.return_value.status = 200
        conn.getresponse.return_value.read.return_value = b'{"models":[{}]}'
        with (
            patch.object(g.psutil, "process_iter", return_value=[p]),
            patch.object(g.http.client, "HTTPConnection", return_value=conn),
        ):
            with self.assertRaisesRegex(g.GuardError, "residency present/unknown"):
                g.preflight(g.load_plan())


@unittest.skipUnless(os.name == "nt", "Native no-load Windows Job fixture")
class WindowsOwnershipFixture(unittest.TestCase):
    def test_benign_suspended_python_job_retired(self):
        owner = g.DiagnosticOwnership()
        p = None
        try:
            p = subprocess.Popen(
                [sys.executable, "-B", "-c", "import time; time.sleep(30)"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=4 | 0x08000000,
            )
            owner.attach(p)
            self.assertTrue(owner.contains(p))
            record = g.identity(p, sys.executable, [])
            self.assertEqual(record["pid"], p.pid)
            g.verify_identity(
                record, p, sys.executable, ["-B", "-c", "import time; time.sleep(30)"]
            )
            g.psutil.Process(p.pid).resume()
            owner.retire(p)
            self.assertIsNotNone(p.poll())
            self.assertEqual(owner.active(), 0)
        finally:
            if p and p.poll() is None:
                owner.retire(p)
            owner.close()


if __name__ == "__main__":
    result = unittest.main(verbosity=2, exit=False).result
    (g.ROOT / "guard-qualification.json").write_text(
        json.dumps(
            {
                "tests": result.testsRun,
                "failures": len(result.failures),
                "errors": len(result.errors),
                "no_model_load": True,
                "native_child": "benign suspended Python sleep fixture only",
                "removed_fixtures": CLEANUP,
                "removed_bytes": sum(x["removed_bytes"] for x in CLEANUP),
            },
            indent=2,
        )
    )
    raise SystemExit(not result.wasSuccessful())
