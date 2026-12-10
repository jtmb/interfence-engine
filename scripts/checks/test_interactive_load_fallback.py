"""CPU-only checks of queued load selection, with no engine or GPU calls."""

import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import guarded_qwen_backend
import interactive_guard_settings
import interactive_load_fallback as fallback
import native_allocation_runtime as native
import cybertiel_model
from cybertiel_model import NATIVE
import routing_backend
from routing_backend import Idle, LoadRejected, RoutingBackend


GIB = 2**30


def write_json(path, value):
    raw = json.dumps(value).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


def headroom(ram, commit):
    return dict(
        at=time.monotonic(),
        query_seconds=0.001,
        available_ram_bytes=ram * GIB,
        commit_headroom_bytes=commit * GIB,
    )


class InteractiveLoadFallbackTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory(prefix="strata-load-selection-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        base = root / "baseline"
        base.mkdir()
        exe = base / "llama-server.exe"
        exe.write_bytes(b"synthetic executable")
        (base / "ggml-vulkan.dll").write_bytes(b"baseline DLL")
        bundle = root / "mapped" / "runtime"
        bundle.mkdir(parents=True)
        (bundle / exe.name).write_bytes(exe.read_bytes())
        self.bundle_member = bundle / "ggml-vulkan.dll"
        self.bundle_member.write_bytes(b"mapped adapter DLL")
        manifest = bundle.parent / "runtime-bundle.json"
        manifest_pin = write_json(
            manifest,
            dict(
                state="built_not_model_qualified",
                native_policy_cpu_tests=True,
                model_loaded=False,
                installed_runtime_unchanged=True,
                runtime_directory=str(bundle),
                files=[
                    dict(
                        name=path.name,
                        bytes=path.stat().st_size,
                        sha256=native.sha(path),
                    )
                    for path in (bundle / exe.name, self.bundle_member)
                ],
            ),
        )
        self.copied = dict(
            engine="llamacpp",
            model_name=NATIVE,
            qwen_guard="cybertiel-conservative-v1",
            exe=str(exe),
            exe_sha256=native.sha(exe),
            max_context=131072,
            managed_id="fixture-copied",
            args=[
                "-m",
                "fixture.gguf",
                "--load-mode",
                "none",
                "--ctx-size",
                "131072",
                "--cache-type-k",
                "q8_0",
                "--cache-type-v",
                "q8_0",
            ],
        )
        self.mapped = dict(
            self.copied,
            managed_id="fixture-mapped",
            native_allocation=dict(
                adapter=native.ADAPTER,
                manifest=str(manifest),
                manifest_sha256=manifest_pin,
            ),
        )
        primary = root / "copied.json"
        self.alternate = root / "mapped.json"
        pin = write_json(primary, self.copied)
        self.capability = dict(
            version=1,
            copied_profile_sha256=pin,
            mapped_profile=self.alternate.name,
            mapped_profile_sha256=write_json(self.alternate, self.mapped),
            copied=dict(available_ram_bytes=20 * GIB, commit_headroom_bytes=30 * GIB),
            mapped=dict(available_ram_bytes=10 * GIB, commit_headroom_bytes=15 * GIB),
        )
        self.entry = dict(
            profile=str(primary),
            profile_sha256=pin,
            interactive_load_fallback=self.capability,
        )
        self.enterContext(patch.object(native, "OWNED_ROOT", root))
        self.enterContext(patch.object(fallback, "runtime_plan", side_effect=self.plan))
        self.sample = self.enterContext(
            patch.object(
                fallback, "host_memory_sample", side_effect=lambda: headroom(25, 35)
            )
        )
        self.guard = self.enterContext(
            patch.object(guarded_qwen_backend, "GuardedQwen")
        )
        self.settings = dict(
            values=interactive_guard_settings.defaults(), revision="fixture-settings"
        )
        self.enterContext(
            patch.object(interactive_guard_settings, "load", return_value=self.settings)
        )

    @staticmethod
    def plan(config, model, port):
        head = dict(path="fixture.gguf", integrated=True, sha256="a" * 64, bytes=100)
        plan = dict(
            exe=config["exe"],
            port=port,
            model=head,
            verified_head=head,
            argv=[*config["args"], "--port", str(port), "--alias", model],
            managed_profile_id=config["managed_id"],
        )
        if "native_allocation" in config:
            plan["allocation_capabilities"] = dict(
                adapter="llamacpp-file-backed-v1", interactive_default="file-backed"
            )
            return native.prepare_plan(plan, config["native_allocation"], model)
        return plan

    def backend(self, *, benchmark=False, opt_in=True):
        backend = RoutingBackend(
            "fixture", None, cybertiel_benchmark_seconds=60 if benchmark else None
        )
        entry = (
            self.entry
            if opt_in
            else {
                k: v for k, v in self.entry.items() if k != "interactive_load_fallback"
            }
        )
        with patch.object(backend, "_engine_processes", return_value=[]):
            backend.start(NATIVE, entry)
        self.sample.assert_not_called()
        self.guard.assert_not_called()
        return backend

    def test_ample_loads_copied_and_low_ram_or_commit_loads_mapped(self):
        for ram, commit, config in (
            (20, 30, self.copied),
            (12, 35, self.mapped),
            (25, 18, self.mapped),
        ):
            with self.subTest(ram=ram, commit=commit):
                backend = self.backend()
                self.sample.side_effect = lambda: headroom(ram, commit)
                backend.load()
                self.sample.assert_called_once_with()
                self.guard.assert_called_once()
                self.guard.return_value.start.assert_called_once_with()
                self.assertEqual(self.guard.call_args.args[:2], (config, NATIVE))
                name = "copied" if config is self.copied else "mapped"
                self.assertEqual(
                    self.guard.call_args.kwargs["recipe_startup_cutoffs"],
                    self.capability[name],
                )
                self.assertIs(
                    self.guard.call_args.kwargs["interactive_settings"], self.settings
                )
                self.assertEqual(backend.config, self.copied)
                self.guard.reset_mock()
                self.sample.reset_mock()

    def test_capacity_is_compared_by_field_name_not_declaration_order(self):
        # JSON object order is not significant: a declaration written with the
        # commit field first must not swap RAM and commit during selection.
        self.capability["copied"] = dict(
            commit_headroom_bytes=10 * GIB, available_ram_bytes=20 * GIB
        )
        self.capability["mapped"] = dict(
            commit_headroom_bytes=5 * GIB, available_ram_bytes=10 * GIB
        )
        self.sample.side_effect = lambda: headroom(15, 25)
        backend = self.backend()
        backend.load()
        self.assertEqual(self.guard.call_args.args[0], self.mapped)
        self.assertEqual(
            self.guard.call_args.kwargs["recipe_startup_cutoffs"],
            dict(available_ram_bytes=10 * GIB, commit_headroom_bytes=5 * GIB),
        )

    def test_invalid_alternate_is_rejected_even_when_copied_fits(self):
        for failure in ("hash", "recipe", "bundle"):
            with self.subTest(failure=failure):
                if failure == "hash":
                    write_json(self.alternate, {**self.mapped, "args": []})
                    message = "profile hash differs"
                elif failure == "recipe":
                    changed = {
                        **self.mapped,
                        "args": [*self.mapped["args"], "--temp", "0.1"],
                    }
                    self.capability["mapped_profile_sha256"] = write_json(
                        self.alternate, changed
                    )
                    message = "recipes differ"
                else:
                    self.capability["mapped_profile_sha256"] = write_json(
                        self.alternate, self.mapped
                    )
                    self.bundle_member.write_bytes(b"corrupted adapter")
                    message = "bundle changed"
                with self.assertRaisesRegex(LoadRejected, message):
                    self.backend().load()
                self.sample.assert_not_called()
                self.guard.assert_not_called()

    def test_unknown_stale_or_insufficient_host_capacity_never_starts(self):
        for sample, message in (
            (None, "unavailable"),
            ({**headroom(25, 35), "at": time.monotonic() - 5}, "stale"),
            ({**headroom(25, 35), "query_seconds": 5}, "stale"),
            ({**headroom(25, 35), "commit_headroom_bytes": None}, "unknown"),
            (headroom(9, 30), "below both"),
        ):
            with self.subTest(message=message):
                backend = self.backend()
                self.sample.side_effect = lambda: sample
                with self.assertRaisesRegex(LoadRejected, message):
                    backend.load()
                self.assertIsInstance(backend.process, Idle)
                self.guard.assert_not_called()
                self.sample.reset_mock()

    def test_guard_refusal_does_not_attempt_mapped_recipe(self):
        backend = self.backend()
        self.guard.return_value.start.side_effect = RuntimeError("guard failed")
        self.guard.return_value.rejection_message.return_value = (
            "existing guard refused"
        )
        with self.assertRaisesRegex(LoadRejected, "existing guard refused"):
            backend.load()
        self.assertEqual(self.guard.call_args.args[0], self.copied)
        self.guard.return_value.start.assert_called_once_with()
        self.guard.assert_called_once()
        self.sample.assert_called_once_with()

    def test_non_opted_in_and_benchmark_paths_never_sample(self):
        for benchmark, opt_in in ((False, False), (True, True)):
            with self.subTest(benchmark=benchmark):
                self.backend(benchmark=benchmark, opt_in=opt_in).load()
                self.guard.assert_called_once()
                self.assertEqual(self.guard.call_args.args[0], self.copied)
                self.assertEqual(
                    self.guard.call_args.kwargs["benchmark_seconds"],
                    60 if benchmark else None,
                )
                self.sample.assert_not_called()
                self.assertNotIn("recipe_startup_cutoffs", self.guard.call_args.kwargs)
                self.guard.reset_mock()


class CanonicalLoadFallbackTests(unittest.TestCase):
    def test_copied_and_wrapped_mapped_startup_refuse_below_the_selected_cutoffs(self):
        guard = guarded_qwen_backend.guard
        copied = cybertiel_model.managed_profile(cybertiel_model.MANAGED_COPIED)
        mapped_path = (
            Path(__file__).resolve().parents[2]
            / "deploy"
            / "profiles"
            / "cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-adaptive-cold-mtp-v3.json"
        )
        mapped = json.loads(mapped_path.read_text(encoding="utf-8"))
        descriptor = mapped["native_allocation"]
        settings = dict(
            values=interactive_guard_settings.defaults(), revision="fixture"
        )
        actual_file_hash = routing_backend.file_hash
        with TemporaryDirectory(prefix="strata-canonical-selection-") as tmp:
            primary = Path(tmp) / "copied.json"
            alternate = primary.with_name(mapped_path.name)
            wrapped_exe = alternate.with_name("wrapped") / Path(copied["exe"]).name
            pin = write_json(primary, copied)
            alternate.write_bytes(mapped_path.read_bytes())
            copied_limits = dict(
                available_ram_bytes=20 * GIB, commit_headroom_bytes=30 * GIB
            )
            mapped_limits = dict(
                available_ram_bytes=10 * GIB, commit_headroom_bytes=15 * GIB
            )
            entry = dict(
                profile=str(primary),
                profile_sha256=pin,
                interactive_load_fallback=dict(
                    version=1,
                    copied_profile_sha256=pin,
                    mapped_profile=alternate.name,
                    mapped_profile_sha256=actual_file_hash(alternate),
                    copied=copied_limits,
                    mapped=mapped_limits,
                ),
            )

            def file_hash(path):
                if str(path) in (copied["exe"], str(wrapped_exe)):
                    return copied["exe_sha256"]
                return actual_file_hash(path)

            telemetry = Mock()
            telemetry.sample.side_effect = lambda: dict(
                at=time.monotonic(),
                available_ram=25 * GIB,
                committed=20 * GIB,
                commit_limit=60 * GIB,
                gpu_dedicated=GIB,
                gpu_shared=0,
                gpu_total=20 * GIB,
                pages_input=0,
                pages_output=0,
                new_errors=[],
                events_ok=True,
            )
            real_run_guard = guard.run_guard

            def run_guard(*args, **kwargs):
                return real_run_guard(
                    *args, telemetry_factory=lambda: telemetry, **kwargs
                )

            with (
                patch.object(fallback, "file_hash", side_effect=file_hash),
                patch.object(routing_backend, "file_hash", side_effect=file_hash),
                patch.object(
                    native, "verified_bundle", return_value=wrapped_exe
                ) as bundle,
                patch.object(interactive_guard_settings, "load", return_value=settings),
                patch.object(guard, "ROOT", Path(tmp)),
                patch.object(guard, "preflight"),
                patch.object(guard, "run_guard", side_effect=run_guard) as start,
                patch.object(
                    guarded_qwen_backend.GuardedQwen, "owner_factory"
                ) as owner,
            ):
                for mode, ram, commit, expected_cutoffs in (
                    ("none", 20, 30, copied_limits),
                    ("mmap", 10, 15, mapped_limits),
                ):
                    with self.subTest(mode=mode):
                        bundle.reset_mock()
                        start.reset_mock()
                        backend = RoutingBackend("fixture", None)
                        with patch.object(
                            backend, "_engine_processes", return_value=[]
                        ):
                            backend.start(NATIVE, entry)
                        with (
                            patch.object(
                                fallback,
                                "host_memory_sample",
                                side_effect=lambda: headroom(ram, commit),
                            ) as sample,
                            patch.object(
                                guard,
                                "host_memory_sample",
                                side_effect=lambda: headroom(ram - 1, commit - 1),
                            ) as recheck,
                            self.assertRaisesRegex(
                                LoadRejected,
                                "Before ownership: .* below the selected load recipe cutoff",
                            ),
                        ):
                            backend.load()
                        session = backend.qwen_session
                        start.assert_called_once()
                        environment = start.call_args.kwargs["environment"]
                        sample.assert_called_once_with()
                        recheck.assert_called_once_with()
                        owner.assert_not_called()
                        self.assertEqual(
                            session.report["recipe_startup_cutoffs"],
                            expected_cutoffs,
                        )
                        self.assertEqual(session.plan["context_capacity"], 131072)
                        self.assertEqual(
                            (session.plan["target_kv"], session.plan["draft_kv"]),
                            ("q8_0", "q8_0"),
                        )
                        self.assertEqual(
                            session.plan["allocation_policy"]["effective_mode"], mode
                        )
                        self.assertEqual(
                            session.plan["effective_interactive_policy"],
                            interactive_guard_settings.resolve(settings["values"]),
                        )
                        bundle.assert_called_with(descriptor, copied["exe"])
                        if mode == "none":
                            self.assertEqual(session.plan["exe"], copied["exe"])
                            self.assertEqual(
                                session.plan["managed_profile_id"],
                                cybertiel_model.MANAGED_COPIED,
                            )
                            self.assertNotIn(native.ENV, environment)
                            bundle.assert_called_once()
                        else:
                            self.assertEqual(session.plan["exe"], str(wrapped_exe))
                            self.assertEqual(
                                session.plan["managed_profile_id"],
                                cybertiel_model.MANAGED_ADAPTIVE,
                            )
                            self.assertIn(native.ENV, environment)
                            self.assertEqual(bundle.call_count, 2)
