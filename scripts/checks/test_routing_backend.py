"""CPU-only checks for transitions from a retired native backend to llama.cpp."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
from routing_backend import RoutingBackend, Idle, LoadRejected
from model_controller import Busy


class Dead:
    def poll(self):
        return 0


class RoutingTests(unittest.TestCase):
    def test_private_comparison_forwards_both_guards_and_refuses_settings_drift(self):
        backend = RoutingBackend("fixture", None)
        backend.llama = True
        backend.config = {
            "engine": "llamacpp",
            "qwen_guard": "cybertiel-conservative-v1",
        }
        backend.selected = "private-arm-b"
        backend.qwen_session = None
        backend.host_ram_comparison = {"seconds": 90, "guard_revision": "a" * 64}
        settings = {"revision": "a" * 64, "values": {}}
        with (
            patch("interactive_guard_settings.load", return_value=settings) as load,
            patch("guarded_qwen_backend.GuardedQwen") as session,
        ):
            load.return_value = {**settings, "revision": "b" * 64}
            with self.assertRaisesRegex(LoadRejected, "revision changed"):
                backend.load()
            session.assert_not_called()
            load.return_value = settings
            backend.load()
            self.assertIs(session.call_args.kwargs["host_ram_comparison"], True)
            self.assertEqual(session.call_args.kwargs["benchmark_seconds"], 90)
            self.assertIs(session.call_args.kwargs["interactive_settings"], settings)

    def test_pressure_defers_a_new_request_without_native_send_or_unload(self):
        backend = RoutingBackend("fixture", None)
        backend.llama = True
        backend.qwen_session = Mock()
        backend.qwen_session.wait_for_capacity.side_effect = Busy("Model kept loaded")
        with (
            patch("model_controller.Backend.request") as send,
            patch.object(backend, "unload") as unload,
        ):
            with self.assertRaisesRegex(Busy, "kept loaded"):
                backend.request("POST", "/v1/chat/completions", b'{"messages":[]}')
            send.assert_not_called()
            unload.assert_not_called()

    def test_benchmark_selection_and_load_use_real_guarded_session(self):
        import cybertiel_model
        import guarded_qwen_backend

        cfg = json.loads(
            Path(
                r"D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json"
            ).read_text("utf-8-sig")
        )
        for seconds, no_op, cpu23, cpu24, rebar in (
            (None, False, False, False, False),
            (900, False, False, False, False),
            (900, True, False, False, False),
            (900, True, True, False, False),
            (900, False, False, True, False),
            (900, False, False, False, True),
        ):
            with (
                self.subTest(
                    seconds=seconds, no_op=no_op, cpu23=cpu23, cpu24=cpu24, rebar=rebar
                ),
                tempfile.TemporaryDirectory(dir=r"D:\Codex\strata\state\tmp") as folder,
            ):
                path = Path(folder) / "profile.json"
                path.write_text(json.dumps(cfg))
                backend = RoutingBackend(
                    "fixture",
                    None,
                    cybertiel_benchmark_seconds=seconds,
                    cybertiel_benchmark_no_op_offload=no_op,
                    cybertiel_benchmark_cpu_gate_up23=cpu23,
                    cybertiel_benchmark_cpu24_v2_vision_min1024=cpu24,
                    cybertiel_benchmark_cpu24_min1024_rebar=rebar,
                )
                with patch.object(backend, "_engine_processes", return_value=[]):
                    backend.start(
                        cybertiel_model.NATIVE,
                        {
                            "profile": str(path),
                            "profile_sha256": hashlib.sha256(
                                path.read_bytes()
                            ).hexdigest(),
                        },
                    )
                with patch.object(guarded_qwen_backend.GuardedQwen, "start") as start:
                    backend.load()
                start.assert_called_once()
                session = backend.qwen_session
                self.assertEqual(
                    session.guard_options["extra_startup_reserve"], seconds is not None
                )
                self.assertEqual(
                    session.guard_options["require_dedicated_vram_reserve"],
                    seconds is not None,
                )
                self.assertEqual(
                    session.guard_options["limit_shared_gpu_growth"],
                    seconds is not None,
                )
                self.assertEqual(session.guard_options["action_timeout"], seconds)
                self.assertEqual(
                    "--no-op-offload" in session.plan["argv"], no_op or cpu24 or rebar
                )
                expected = guarded_qwen_backend.runtime_plan(
                    cfg, cybertiel_model.NATIVE, 19082
                )["argv"]
                if rebar:
                    candidate = cybertiel_model.cpu24_min1024_rebar_benchmark_plan(cfg)[
                        "argv"
                    ]
                    expected = list(candidate)
                    expected[expected.index("--port") + 1] = "19082"
                elif cpu24:
                    candidate = cybertiel_model.gate_up24_noop_benchmark_plan(cfg)[
                        "argv"
                    ]
                    expected = list(candidate)
                    expected[expected.index("--port") + 1] = "19082"
                    expected[expected.index("--host") : expected.index("--host")] = [
                        "--image-min-tokens",
                        "1024",
                    ]
                elif cpu23:
                    candidate = cybertiel_model.gate_up23_benchmark_plan(cfg)["argv"]
                    expected[expected.index("--override-tensor") + 1] = candidate[
                        candidate.index("--override-tensor") + 1
                    ]
                actual = list(session.plan["argv"])
                if no_op:
                    actual.remove("--no-op-offload")
                self.assertEqual(actual, expected)
                self.assertEqual(backend.config, cfg)
                backend.unload()
        with self.assertRaises(ValueError):
            RoutingBackend("fixture", None, cybertiel_benchmark_no_op_offload=True)
        with self.assertRaises(ValueError):
            RoutingBackend(
                "fixture",
                None,
                cybertiel_benchmark_seconds=900,
                cybertiel_benchmark_cpu_gate_up23=True,
            )
        with self.assertRaises(ValueError):
            RoutingBackend(
                "fixture", None, cybertiel_benchmark_cpu24_v2_vision_min1024=True
            )
        with self.assertRaises(ValueError):
            RoutingBackend(
                "fixture",
                None,
                cybertiel_benchmark_seconds=900,
                cybertiel_benchmark_no_op_offload=True,
                cybertiel_benchmark_cpu24_v2_vision_min1024=True,
            )
        with self.assertRaises(ValueError):
            RoutingBackend(
                "fixture", None, cybertiel_benchmark_cpu24_min1024_rebar=True
            )

    def test_benchmark_rejects_foreign_selection_without_side_effects(self):
        backend = RoutingBackend("fixture", None, cybertiel_benchmark_seconds=900)
        with (
            patch("routing_backend.Path") as path,
            patch("routing_backend.LMStudioBackend") as studio,
            patch.object(backend, "_engine_processes") as processes,
        ):
            path.return_value.read_text.return_value = json.dumps(
                {"engine": "lmstudio"}
            )
            with self.assertRaises(LoadRejected):
                backend.start("foreign", {"profile": "fixture"})
            studio.assert_not_called()
            processes.assert_not_called()
        self.assertIsNone(backend.selected)
        self.assertIsNone(backend.process)

    def test_dead_previous_process_does_not_block_lazy_llama_selection(self):
        with tempfile.TemporaryDirectory(dir=r"D:\Codex\strata\state\tmp") as folder:
            root = Path(folder)
            exe = root / "fixture.bin"
            exe.write_bytes(b"not executable")
            cfg = root / "profile.json"
            cfg.write_text(
                json.dumps(
                    {
                        "engine": "llamacpp",
                        "exe": str(exe),
                        "exe_sha256": hashlib.sha256(exe.read_bytes()).hexdigest(),
                    }
                )
            )
            backend = RoutingBackend("fixture", None)
            backend.process = Dead()
            backend._engine_processes = lambda: []
            backend.start(
                "nine",
                {
                    "profile": str(cfg),
                    "profile_sha256": hashlib.sha256(cfg.read_bytes()).hexdigest(),
                },
            )
            self.assertIsInstance(backend.process, Idle)
            self.assertFalse(backend.status()["loaded"])
            backend.active = 1
            with self.assertRaises(Busy):
                backend.unload()
            backend.active = 0
            backend.stop()
            self.assertIsNone(backend.process)

    def test_failed_selection_still_has_readable_unloaded_status(self):
        backend = RoutingBackend("fixture", None)
        backend.llama = True
        self.assertFalse(backend.status()["loaded"])
        self.assertEqual(backend.status()["activity"]["in_flight"], 0)


if __name__ == "__main__":
    unittest.main()
