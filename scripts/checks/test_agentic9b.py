"""CPU-only admission/fixture checks for the explicit 9B quality screen."""

import copy
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import agentic9b_models as assets
import agentic9b_runtime as runtime
import agentic9b_setup as setup
import curate_model_catalog as curation
import build_ornith_draft_vocab as draft_build
import build_ornith_linked_vulkan as linked_build
import build_ornith_chunked_vocab as chunked_build
import build_ornith_gpu_budget as budget_build
import prepare_ornith_draft_vocab as draft_inputs
import agentic9b_screen as screen
import guarded_qwen_backend as managed
import ornith9b_performance as performance
import ornith9b_gpu_profile as gpu_profile
from qwen36_performance_screen import with_ornith_reasoning_budget

BASE = {
    "engine": "llamacpp",
    "exe": r"D:\Codex\strata\llamacpp-b11988\llama-server.exe",
    "exe_sha256": runtime.EXE_SHA256,
    "model_name": "qwen3.8-9b-distill-q8_0",
    "args": [
        "-m",
        runtime.pinned("empero")["path"],
        "--ctx-size",
        "131072",
        "--parallel",
        "1",
        "--cache-type-k",
        "q8_0",
        "--cache-type-v",
        "q8_0",
        "--ubatch-size",
        "256",
        "--jinja",
    ],
}
REFERENCE = """import json, math
def summarize(lines, min_level="INFO"):
    ranks = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "ERROR": 3}
    if min_level not in ranks:
        raise ValueError("unknown level")
    out = {}
    for line in lines:
        try:
            row = json.loads(line)
        except (ValueError, TypeError):
            continue
        if not isinstance(row, dict):
            continue
        service, level, elapsed, message = (row.get(key) for key in ("service", "level", "elapsed_ms", "message"))
        if not isinstance(service, str) or not service or not isinstance(level, str) or level not in ranks or not isinstance(message, str):
            continue
        if isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)) or not math.isfinite(elapsed) or elapsed < 0:
            continue
        if ranks[level] < ranks[min_level]:
            continue
        item = out.setdefault(service, dict(count=0, error_count=0, total_ms=0, last_message=""))
        item["count"] += 1
        item["error_count"] += level == "ERROR"
        item["total_ms"] += elapsed
        item["last_message"] = message
    return out
"""


class AcquisitionTests(unittest.TestCase):
    def test_gpu_budget_patch_is_pinned_to_three_sampling_files_without_guards_or_kernels(
        self,
    ):
        comparison = {
            "status": "ahead",
            "total_commits": 1,
            "files": [
                {"filename": name, "status": "modified", "patch": "@@ -1 +1 @@\n-a\n+b"}
                for name in budget_build.PATHS
            ],
        }
        self.assertIn(b"+++ b/common/sampling.cpp", budget_build.patch_text(comparison))
        comparison["files"][0]["filename"] = "ggml/src/unsafe.cpp"
        with self.assertRaises(RuntimeError):
            budget_build.patch_text(comparison)

    def test_chunked_gpu_head_copy_is_fail_closed_and_bounds_both_transfer_directions(
        self,
    ):
        text = "before\n" + chunked_build.COPY_BEFORE + "after\n"
        changed = chunked_build.chunked_source(text)
        self.assertIn("(8*1024*1024)/row_size", changed)
        self.assertIn("j - i < rows_per_copy", changed)
        self.assertIn(
            "ggml_backend_tensor_set(rows, data.data(), i*row_size, size)", changed
        )
        self.assertNotIn("std::vector<uint8_t> data(ids.size()*row_size)", changed)
        self.assertTrue(changed.startswith("before\n") and changed.endswith("after\n"))
        with self.assertRaises(RuntimeError):
            chunked_build.chunked_source("unknown transfer code")
        with self.assertRaises(RuntimeError):
            chunked_build.chunked_source(text + text)

    def test_linkage_repair_changes_registration_not_loader_guards_or_gpu_kernels(self):
        hook = linked_build.link_hook(
            Path("D:/owned/ggml-vulkan.dll"), Path("D:/owned/backend.lib")
        )
        self.assertIn(
            "target_compile_definitions(ggml PRIVATE GGML_USE_VULKAN GGML_BACKEND_SHARED)",
            hook,
        )
        self.assertIn("cmake_language(DEFER CALL ornith_link_pinned_vulkan)", hook)
        self.assertNotIn("GGML_BACKEND_PATH", hook)
        self.assertNotIn("file(WRITE", hook)
        self.assertNotIn("ggml_backend_init", linked_build.EXPORTS)
        self.assertEqual(
            linked_build.exported_symbols("    1    0 000EF660 ggml_backend_vk_reg\n"),
            {"ggml_backend_vk_reg"},
        )
        with self.assertRaises(ValueError):
            linked_build.link_hook(
                Path("D:/unreviewed;path.dll"), Path("D:/owned/backend.lib")
            )

    def test_draft_vocab_selection_keeps_control_ids_and_uses_no_evaluation_answers(
        self,
    ):
        types = [1] * 100
        types[90] = 3
        types[91] = 4
        ids, fixed = draft_inputs.choose_ids(types, {70: 10, 60: 10, 80: 20}, count=8)
        self.assertEqual(ids, [0, 1, 2, 60, 70, 80, 90, 91])
        self.assertEqual(fixed, 2)
        with self.assertRaises(ValueError):
            draft_inputs.choose_ids(types, {101: 1}, count=8)
        with self.assertRaises(ValueError):
            draft_inputs.choose_ids(types, {}, count=100)
        self.assertFalse(
            any("bench" in name or "test" in name for name in draft_inputs.STDLIB)
        )

    def test_source_stage_keeps_native_no_ui_templates_but_not_long_frontend_paths(
        self,
    ):
        import tarfile

        files = {name: b"native template" for name in draft_build.NATIVE_UI_FILES}
        files["tools/ui/src/long/frontend.svelte"] = b"frontend"
        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            for name, data in files.items():
                item = tarfile.TarInfo("llama.cpp-" + draft_build.COMMIT + "/" + name)
                item.size = len(data)
                tar.addfile(item, io.BytesIO(data))
        tree = {
            "tree": [
                {
                    "path": name,
                    "type": "blob",
                    "mode": "100644",
                    "sha": draft_build.git_blob(data),
                }
                for name, data in files.items()
            ]
        }
        with tempfile.TemporaryDirectory(prefix="ornith-native-ui-input-") as directory:
            source = draft_build.extract_verified(
                archive.getvalue(), Path(directory), tree
            )
            self.assertTrue(
                all((source / name).is_file() for name in draft_build.NATIVE_UI_FILES)
            )
            self.assertFalse((source / "tools/ui/src/long/frontend.svelte").exists())

    def test_draft_vocab_build_patch_is_pinned_to_reviewed_paths_not_gpu_kernels_or_oracles(
        self,
    ):
        comparison = {
            "status": "ahead",
            "total_commits": 1,
            "files": [
                {
                    "filename": name,
                    "status": "modified",
                    "patch": "@@ -1 +1,2 @@\n keep\n+new",
                }
                for name in sorted(draft_build.PATCH_PATHS)
            ],
        }
        data = draft_build.patch_text(comparison)
        self.assertIn(b"+++ b/common/speculative.cpp", data)
        self.assertFalse(
            any(name.startswith("ggml/") for name in draft_build.PATCH_PATHS)
        )
        comparison["files"][0]["filename"] = "../outside"
        with self.assertRaises(RuntimeError):
            draft_build.patch_text(comparison)
        comparison["files"][0]["filename"] = sorted(draft_build.PATCH_PATHS)[0]
        comparison["files"][0]["patch"] = None
        with self.assertRaises(RuntimeError):
            draft_build.patch_text(comparison)

    def test_source_archive_blob_mismatch_or_links_are_rejected_before_any_write(self):
        import tarfile

        archive = io.BytesIO()
        with tarfile.open(fileobj=archive, mode="w:gz") as tar:
            item = tarfile.TarInfo("llama.cpp-" + draft_build.COMMIT + "/test.cpp")
            item.size = 4
            tar.addfile(item, io.BytesIO(b"code"))
        tree = {
            "tree": [
                {"path": "test.cpp", "type": "blob", "sha": "0" * 40, "mode": "100644"}
            ]
        }
        with tempfile.TemporaryDirectory(prefix="ornith-source-guard-") as directory:
            parent = Path(directory)
            with self.assertRaisesRegex(RuntimeError, "blob differs"):
                draft_build.extract_verified(archive.getvalue(), parent, tree)
            self.assertEqual(list(parent.iterdir()), [])
            tree["tree"][0]["sha"] = draft_build.git_blob(b"code")
            source = draft_build.extract_verified(archive.getvalue(), parent, tree)
            self.assertEqual((source / "test.cpp").read_bytes(), b"code")
            (source / "test.cpp").write_bytes(b"user change")
            with self.assertRaisesRegex(RuntimeError, "Existing source differs"):
                draft_build.extract_verified(archive.getvalue(), parent, tree)
            self.assertEqual((source / "test.cpp").read_bytes(), b"user change")
            tree["tree"][0]["mode"] = "120000"
            with self.assertRaisesRegex(RuntimeError, "symlink"):
                draft_build.extract_verified(archive.getvalue(), parent, tree)

    def test_native_launcher_accepts_only_reviewed_private_controller_health_without_running_lifecycle(
        self,
    ):
        path = Path(setup.__file__).with_name("strata-latest.ps1")
        command = r"""
$tokens=$null;$errors=$null
$ast=[Management.Automation.Language.Parser]::ParseFile('__SOURCE__',[ref]$tokens,[ref]$errors)
if($errors.Count){throw 'PowerShell syntax failed'}
$definition=$ast.Find({param($node) $node -is [Management.Automation.Language.FunctionDefinitionAst] -and $node.Name -eq 'Assert-StrataHealth'},$true)
if(-not $definition){throw 'Health validator absent'}
. ([ScriptBlock]::Create($definition.Extent.Text))
$strataCatalog='{"models":{"public":{}},"benchmark_models":{"bench":{}}}'|ConvertFrom-Json
$strataConfig=@{model_name='legacy'}
$health=@{service='strata';controller=1;model='bench';api_key=$true;max_context=131072}
Assert-StrataHealth ([pscustomobject]$health)
Assert-StrataHealth ([pscustomobject]@{service='strata';controller=1;model='public';api_key=$true;max_context=131072})
foreach($change in @(@{model='unknown'},@{controller=0},@{api_key=$false},@{max_context=65536},@{service='other'})) {
    $bad=$health.Clone();foreach($name in $change.Keys){$bad[$name]=$change[$name]}
    $rejected=$false
    try {Assert-StrataHealth ([pscustomobject]$bad)}catch{$rejected=$true}
    if(-not $rejected){throw 'Unreviewed endpoint accepted'}
}
Write-Output 'PRIVATE_CATALOG_HEALTH_PASSED'
""".replace("__SOURCE__", str(path).replace("'", "''"))
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
            capture_output=True,
            text=True,
            timeout=20,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PRIVATE_CATALOG_HEALTH_PASSED", result.stdout)

    def test_pinned_metadata_must_match_independently_reviewed_hash_and_size(self):
        item = assets.identity("ornith")
        valid = [
            {
                "path": item["file"],
                "size": item["bytes"],
                "lfs": {"oid": item["sha256"]},
            }
        ]
        with patch.object(
            assets, "open_url", return_value=io.BytesIO(json.dumps(valid).encode())
        ):
            assets.verify_metadata(item)
        valid[0]["lfs"]["oid"] = "0" * 64
        with patch.object(
            assets, "open_url", return_value=io.BytesIO(json.dumps(valid).encode())
        ):
            with self.assertRaisesRegex(RuntimeError, "metadata differs"):
                assets.verify_metadata(item)

    def test_all_model_paths_are_owned_and_unique(self):
        models = [assets.identity(name) for name in assets.MODELS]
        # One reviewed identity per selection, never a shared or reused id.
        self.assertEqual(len({item["model_id"] for item in models}), len(models))
        self.assertEqual(len({item["path"] for item in models}), len(models))
        for item in models:
            self.assertTrue(item["path"].startswith(str(assets.LIBRARY)))
            self.assertEqual(len(item["revision"]), 40)
            self.assertEqual(len(item["sha256"]), 64)
            self.assertNotIn("F:\\models", item["path"])

    def test_catalog_append_preserves_existing_bytes_and_semantics(self):
        raw = b'{\r\n  "default_model": "old",\r\n  "models": {\r\n    "old": {"name":"unchanged","profile":"p"}\r\n  },\r\n  "keep": [1,2]\r\n}\r\n'
        entries = {"new": {"profile": "new.json", "profile_sha256": "a" * 64}}
        result = setup.append_entries(raw, entries)
        self.assertTrue(result.startswith(raw[: raw.index(b"\r\n  },")]))
        self.assertTrue(result.endswith(b'\r\n  },\r\n  "keep": [1,2]\r\n}\r\n'))
        expected = json.loads(raw)
        expected["models"].update(entries)
        self.assertEqual(json.loads(result), expected)
        with self.assertRaisesRegex(RuntimeError, "already registered"):
            setup.append_entries(raw, {"old": {}})

    def test_future_benchmarks_do_not_reappear_in_the_public_library(self):
        raw = b'{"models":{"public":{"profile":"kept"}},"benchmark_models":{},"default_model":"public"}'
        result = json.loads(
            setup.append_entries(
                raw, {"test": {"profile": "bench"}}, section="benchmark_models"
            )
        )
        self.assertEqual(result["models"], json.loads(raw)["models"])
        self.assertEqual(list(result["benchmark_models"]), ["test"])
        with self.assertRaises(RuntimeError):
            setup.append_entries(raw, {"public": {}}, section="benchmark_models")
        with self.assertRaises(RuntimeError):
            setup.append_entries(
                b'{"models":{}}', {"test": {}}, section="benchmark_models"
            )

    def test_curation_keeps_one_existing_ornith_choice_and_all_other_models(self):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            keep = runtime.profile(
                "ornith",
                mtp=3,
                interactive=True,
                pageable=True,
                backend_sampling=True,
                engine=runtime.MSVC_ENGINE,
                draft_sampling="greedy",
            )
            bench = runtime.profile("ornith", mtp=2, pageable=True)
        self.assertEqual(keep["model_name"], curation.PUBLIC_ORNITH)
        profiles = {cfg["model_name"]: cfg for cfg in (keep, bench)}
        catalog = {
            "default_model": "other",
            "models": {"other": {"name": "original", "profile": "untouched"}},
        }
        for model, cfg in profiles.items():
            catalog["models"][model] = {
                "name": model,
                "profile": str(
                    assets.WORK / "profiles" / runtime.profile_basename(cfg)
                ),
            }
        original = copy.deepcopy(catalog)
        after, moved = curation.curate(catalog, profiles)
        self.assertEqual(catalog, original)
        self.assertEqual(after["models"]["other"], original["models"]["other"])
        self.assertEqual(after["default_model"], "other")
        self.assertEqual(moved, [bench["model_name"]])
        self.assertEqual(
            after["benchmark_models"][bench["model_name"]],
            catalog["models"][bench["model_name"]],
        )
        self.assertEqual(len(after["models"]), 2)
        bad = copy.deepcopy(profiles)
        bad[bench["model_name"]]["agentic9b_selection"] = "other"
        with self.assertRaises(RuntimeError):
            curation.curate(catalog, bad)


class PlanTests(unittest.TestCase):
    def test_no_spec_reference_keeps_full_target_and_cannot_select_a_pruned_head(self):
        flags = dict(
            mtp=0,
            pageable=True,
            ubatch=128,
            engine=runtime.BUDGET_ENGINE,
            full_draft_head=True,
        )
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            cfg = runtime.profile("ornith", **flags)
            self.assertIn("none", cfg["args"])
            self.assertNotIn("--spec-draft-vocab", cfg["args"])
            self.assertNotIn("--backend-sampling", cfg["args"])
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
            self.assertFalse(plan["mtp_enabled"])
            self.assertEqual(plan["model"]["quantization"], "Q8_0")
            self.assertEqual(plan["context_capacity"], 131072)
            self.assertNotIn("draft_vocab_subset", plan)
            for change in (
                {"full_draft_head": False},
                {"backend_sampling": True},
                {"interactive": True},
            ):
                with self.assertRaises(RuntimeError):
                    runtime.profile("ornith", **{**flags, **change})

    def test_target_sampler_isolation_keeps_gpu_weights_context_precision_and_threads(
        self,
    ):
        flags = dict(
            mtp=3,
            pageable=True,
            ubatch=128,
            draft_sampling="greedy",
            engine=runtime.BUDGET_ENGINE,
        )
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            gpu = runtime.profile("ornith", **flags, backend_sampling=True)
            cpu = runtime.profile("ornith", **flags, backend_sampling=False)
            expected = list(gpu["args"])
            expected.remove("--backend-sampling")
            self.assertEqual(cpu["args"], expected)
            a = runtime.runtime_plan(gpu, gpu["model_name"], 19082)
            b = runtime.runtime_plan(cpu, cpu["model_name"], 19082)
            for key in (
                "model",
                "context_capacity",
                "target_kv",
                "draft_vocab_subset",
                "mtp_depth",
                "ubatch",
                "environment_overrides",
            ):
                self.assertEqual(a[key], b[key])
            self.assertFalse(b["backend_sampling"])
            with self.assertRaises(RuntimeError):
                runtime.profile(
                    "ornith",
                    **{**flags, "engine": runtime.CHUNKED_ENGINE},
                    backend_sampling=False,
                )

    def test_gpu_budget_build_has_a_same_binary_full_head_control_and_pinned_compatibility(
        self,
    ):
        flags = dict(
            mtp=3,
            backend_sampling=True,
            pageable=True,
            ubatch=128,
            draft_sampling="greedy",
            engine=runtime.BUDGET_ENGINE,
        )
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            cfg = runtime.profile("ornith", **flags)
            control = runtime.profile("ornith", **flags, full_draft_head=True)
            self.assertEqual(cfg["exe"], control["exe"])
            self.assertEqual(cfg["exe_sha256"], control["exe_sha256"])
            self.assertEqual(
                cfg["args"], control["args"] + ["--spec-draft-vocab", runtime.VSUB_FILE]
            )
            self.assertNotEqual(
                runtime.profile_basename(cfg), runtime.profile_basename(control)
            )
            self.assertNotIn(
                "draft_vocab_subset",
                runtime.runtime_plan(control, control["model_name"], 19082),
            )
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
            with self.assertRaises(RuntimeError):
                runtime.profile(
                    "ornith",
                    **{**flags, "engine": runtime.CHUNKED_ENGINE},
                    full_draft_head=True,
                )
        info = json.loads(
            (
                assets.ROOT
                / "backend-updates/llamacpp/b12177-vsub-budget/installed.json"
            ).read_text()
        )
        with patch("backend_updates.installed", return_value=info):
            self.assertEqual(runtime.verify_engine(plan), runtime.BUDGET_EXE_SHA256)
        for change in (
            {"gpu_budget_patch_head": "unknown"},
            {"gpu_budget_patch_sha256": "unknown"},
            {"reasoning_and_forced_budget_cpu_tests_passed": False},
        ):
            with patch("backend_updates.installed", return_value={**info, **change}):
                with self.assertRaisesRegex(RuntimeError, "dependency/provenance"):
                    runtime.verify_engine(plan)

    def test_chunked_candidate_retains_exact_request_profile_and_pins_staging_repair(
        self,
    ):
        flags = dict(
            mtp=3,
            backend_sampling=True,
            pageable=True,
            ubatch=128,
            draft_sampling="greedy",
        )
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            old = runtime.profile("ornith", engine=runtime.LINKED_ENGINE, **flags)
            cfg = runtime.profile("ornith", engine=runtime.CHUNKED_ENGINE, **flags)
            self.assertEqual(cfg["args"], old["args"])
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
        info = json.loads(
            (
                assets.ROOT
                / "backend-updates/llamacpp/b12177-vsub-chunked/installed.json"
            ).read_text()
        )
        with patch("backend_updates.installed", return_value=info):
            self.assertEqual(runtime.verify_engine(plan), runtime.VSUB_EXE_SHA256)
        for change in (
            {"draft_head_copy_max_bytes": 272 * 2**20},
            {"chunked_source_sha256": "unknown"},
            {"cross_chunk_cpu_fixture_passed": False},
        ):
            with patch("backend_updates.installed", return_value={**info, **change}):
                with self.assertRaisesRegex(RuntimeError, "dependency/provenance"):
                    runtime.verify_engine(plan)

    def test_linked_candidate_pins_changed_registry_bundle_without_precision_or_profile_drift(
        self,
    ):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            flags = dict(
                mtp=3,
                backend_sampling=True,
                pageable=True,
                ubatch=128,
                draft_sampling="greedy",
            )
            old = runtime.profile("ornith", engine=runtime.VSUB_ENGINE, **flags)
            cfg = runtime.profile("ornith", engine=runtime.LINKED_ENGINE, **flags)
            self.assertEqual(cfg["args"], old["args"])
            self.assertEqual(cfg["exe_sha256"], old["exe_sha256"])
            self.assertNotEqual(cfg["exe"], old["exe"])
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
            info = json.loads(
                (
                    assets.ROOT
                    / "backend-updates/llamacpp/b12177-vsub-linked/installed.json"
                ).read_text()
            )
            with patch("backend_updates.installed", return_value=info):
                self.assertEqual(runtime.verify_engine(plan), runtime.VSUB_EXE_SHA256)
            with patch("backend_updates.installed", return_value={**info, "files": {}}):
                with self.assertRaisesRegex(RuntimeError, "dependency/provenance"):
                    runtime.verify_engine(plan)
            with patch(
                "backend_updates.installed",
                return_value={**info, "vulkan_registration": "dynamic"},
            ):
                with self.assertRaisesRegex(RuntimeError, "dependency/provenance"):
                    runtime.verify_engine(plan)

    def test_optional_draft_subset_keeps_original_profiles_admissible_without_loading(
        self,
    ):
        cfg = runtime.profile("ornith", mtp=0)
        plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
        self.assertNotIn("draft_vocab_subset", plan)
        self.assertTrue(runtime.verify_artifact(plan))

    def test_draft_subset_is_only_a_pinned_q8_proposal_head_not_target_quantization_or_vocabulary(
        self,
    ):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            flags = dict(
                mtp=3,
                backend_sampling=True,
                pageable=True,
                ubatch=128,
                draft_sampling="greedy",
            )
            control = runtime.profile("ornith", engine=runtime.MSVC_ENGINE, **flags)
            cfg = runtime.profile("ornith", engine=runtime.VSUB_ENGINE, **flags)
            self.assertEqual(
                cfg["args"], control["args"] + ["--spec-draft-vocab", runtime.VSUB_FILE]
            )
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
            self.assertEqual(
                (
                    plan["context_capacity"],
                    plan["target_kv"],
                    plan["model"]["quantization"],
                ),
                (131072, "q8_0", "Q8_0"),
            )
            self.assertEqual(
                plan["model"],
                runtime.runtime_plan(control, control["model_name"], 19082)["model"],
            )
            self.assertEqual(
                plan["draft_vocab_subset"]["target_full_vocabulary"], 248320
            )
            self.assertEqual(plan["draft_vocab_subset"]["rows"], 65536)
            self.assertTrue(plan["backend_sampling"])
            self.assertEqual(plan["environment_overrides"], {})
            for change in (
                {"interactive": True},
                {"mtp": 6},
                {"ubatch": 256},
                {"draft_sampling": "probabilistic"},
            ):
                with self.assertRaises(RuntimeError):
                    runtime.profile(
                        "ornith", engine=runtime.VSUB_ENGINE, **{**flags, **change}
                    )

    def test_source_built_vocabulary_and_every_native_dependency_are_pinned(self):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            cfg = runtime.profile(
                "ornith",
                mtp=3,
                backend_sampling=True,
                pageable=True,
                ubatch=128,
                draft_sampling="greedy",
                engine=runtime.VSUB_ENGINE,
            )
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
        info = json.loads(
            (
                assets.ROOT / "backend-updates/llamacpp/b12177-vsub/installed.json"
            ).read_text()
        )
        with patch("backend_updates.installed", return_value=info):
            self.assertEqual(runtime.verify_engine(plan), runtime.VSUB_EXE_SHA256)
        with patch("backend_updates.installed", return_value={**info, "files": {}}):
            with self.assertRaisesRegex(RuntimeError, "dependency/provenance"):
                runtime.verify_engine(plan)
        with (
            patch("backend_updates.installed", return_value=info),
            patch.object(runtime.Path, "read_bytes", return_value=b"changed list"),
        ):
            with self.assertRaisesRegex(RuntimeError, "vocabulary changed"):
                runtime.verify_engine(plan)

    def test_gpu_profiler_is_one_scoped_diagnostic_without_precision_or_cpu_changes(
        self,
    ):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            options = dict(
                mtp=3,
                backend_sampling=True,
                pageable=True,
                engine=runtime.MSVC_ENGINE,
                draft_sampling="greedy",
                ubatch=128,
            )
            before = runtime.profile("ornith", **options)
            cfg = runtime.profile("ornith", **options, gpu_kernel="profile")
            self.assertEqual(cfg["args"], before["args"])
            self.assertNotEqual(cfg["model_name"], before["model_name"])
            self.assertTrue(
                runtime.profile_basename(cfg).endswith("-gpu-profile-q8-screen.json")
            )
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
            expected = {
                "GGML_VK_PERF_LOGGER": "1",
                "GGML_VK_PERF_LOGGER_FREQUENCY": "128",
            }
            self.assertEqual(plan["environment_overrides"], expected)
            self.assertEqual(
                runtime.environment_for_plan(plan, {"TEMP": "owned"}),
                {"TEMP": "owned", **expected},
            )
            session = managed.GuardedQwen(
                cfg, cfg["model_name"], 19082, Mock(), "fixture-key"
            )
            self.assertEqual(session.environment["GGML_VK_PERF_LOGGER"], "1")
            self.assertEqual(session.guard_options["action_timeout"], 600)
            for change in (
                {"interactive": True},
                {"mtp": 6},
                {"ubatch": 256},
                {"engine": "b11988"},
            ):
                with self.assertRaises(RuntimeError):
                    runtime.profile(
                        "ornith", **{**options, **change}, gpu_kernel="profile"
                    )
            with self.assertRaises(RuntimeError):
                runtime.environment_for_plan(
                    plan, {"GGML_VK_PERF_LOGGER_FREQUENCY": "1"}
                )

    def test_gpu_mmq_override_is_scoped_and_preserves_cpu_context_and_quantization(
        self,
    ):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            cfg = runtime.profile(
                "ornith",
                mtp=6,
                backend_sampling=True,
                pageable=True,
                engine=runtime.MSVC_ENGINE,
                draft_sampling="greedy",
                ubatch=128,
                gpu_kernel="mmq",
            )
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
            self.assertEqual(
                plan["environment_overrides"], {"GGML_VK_DISABLE_MMVQ": "1"}
            )
            self.assertEqual(
                (
                    plan["context_capacity"],
                    plan["target_kv"],
                    plan["model"]["quantization"],
                ),
                (131072, "q8_0", "Q8_0"),
            )
            before = {"PATH": "unchanged", "TEMP": "owned"}
            result = runtime.environment_for_plan(plan, before)
            self.assertEqual(before, {"PATH": "unchanged", "TEMP": "owned"})
            self.assertEqual(result, {**before, "GGML_VK_DISABLE_MMVQ": "1"})
            session = managed.GuardedQwen(
                cfg, cfg["model_name"], 19082, Mock(), "fixture-key"
            )
            self.assertEqual(session.environment["GGML_VK_DISABLE_MMVQ"], "1")
            self.assertEqual(
                session.guard_options["require_dedicated_vram_reserve"], True
            )
            for flag in (
                "--threads",
                "--threads-batch",
                "--override-tensor",
                "--cpu-moe",
            ):
                self.assertEqual(cfg["args"].count(flag), BASE["args"].count(flag))
            with self.assertRaises(RuntimeError):
                runtime.environment_for_plan(plan, {"GGML_VK_FORCE_MMVQ": "1"})
            with self.assertRaises(RuntimeError):
                runtime.profile("ornith", gpu_kernel="mmq")

    def test_exact_msvc_native_subset_is_owned_pinned_and_not_an_lmstudio_service(self):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            cfg = runtime.profile(
                "ornith",
                mtp=3,
                backend_sampling=True,
                pageable=True,
                engine=runtime.MSVC_ENGINE,
                draft_sampling="greedy",
            )
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
            self.assertEqual(cfg["engine"], "llamacpp")
            self.assertNotIn(".lmstudio", cfg["exe"])
            self.assertEqual(cfg["exe_sha256"], runtime.MSVC_EXE_SHA256)
            self.assertTrue(cfg["model_name"].endswith("-b12177-msvc-greedy-draft"))
        info = json.loads(
            (
                assets.ROOT / "backend-updates/llamacpp/b12177-msvc/installed.json"
            ).read_text()
        )
        with patch("backend_updates.installed", return_value=info):
            self.assertEqual(runtime.verify_engine(plan), runtime.MSVC_EXE_SHA256)
        with patch("backend_updates.installed", return_value={**info, "files": {}}):
            with self.assertRaisesRegex(RuntimeError, "dependency bundle differs"):
                runtime.verify_engine(plan)

    def test_greedy_drafts_do_not_change_target_sampling_thinking_or_precision(self):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            original = runtime.profile(
                "ornith",
                mtp=3,
                backend_sampling=True,
                pageable=True,
                engine=runtime.PARITY_ENGINE,
            )
            candidate = runtime.profile(
                "ornith",
                mtp=3,
                backend_sampling=True,
                pageable=True,
                engine=runtime.PARITY_ENGINE,
                draft_sampling="greedy",
            )
            expected = list(original["args"])
            expected[expected.index("--spec-draft-sampling") + 1] = "greedy"
            self.assertEqual(candidate["args"], expected)
            plan = runtime.runtime_plan(candidate, candidate["model_name"], 19082)
            self.assertEqual(
                (
                    plan["context_capacity"],
                    plan["target_kv"],
                    plan["model"]["quantization"],
                ),
                (131072, "q8_0", "Q8_0"),
            )
            body = screen.model_config(candidate["model_name"])["body"]
            self.assertEqual(body["temperature"], 0.6)
            self.assertTrue(body["chat_template_kwargs"]["enable_thinking"])
            for flags in ({"mtp": 3}, {"mtp": 0, "engine": runtime.PARITY_ENGINE}):
                with self.assertRaises(RuntimeError):
                    runtime.profile("ornith", draft_sampling="greedy", **flags)

    def test_parity_engine_is_an_explicit_ornith_only_clone_with_unchanged_arguments(
        self,
    ):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            original = runtime.profile("ornith", mtp=6, pageable=True)
            candidate = runtime.profile(
                "ornith", mtp=6, pageable=True, engine=runtime.PARITY_ENGINE
            )
            self.assertEqual(candidate["args"], original["args"])
            self.assertEqual(runtime.profile("ornith", mtp=6, pageable=True), original)
            self.assertEqual(candidate["exe"], runtime.PARITY_EXE)
            self.assertEqual(candidate["exe_sha256"], runtime.PARITY_EXE_SHA256)
            self.assertNotIn(".lmstudio", candidate["exe"])
            plan = runtime.runtime_plan(candidate, candidate["model_name"], 19082)
            self.assertEqual(
                (
                    plan["context_capacity"],
                    plan["target_kv"],
                    plan["model"]["quantization"],
                ),
                (131072, "q8_0", "Q8_0"),
            )
            self.assertEqual(
                runtime.profile_basename(candidate),
                "ornith-mtp6-pageable-b12177-q8-screen.json",
            )
            with self.assertRaises(RuntimeError):
                runtime.profile("empero", engine=runtime.PARITY_ENGINE)
            with self.assertRaises(RuntimeError):
                runtime.profile("ornith", engine="unreviewed")
            session = managed.GuardedQwen(
                candidate, candidate["model_name"], 19082, Mock(), "fixture-key"
            )
            self.assertEqual(
                session.guard_options,
                {
                    "action_timeout": 600,
                    "extra_startup_reserve": True,
                    "require_dedicated_vram_reserve": True,
                    "limit_shared_gpu_growth": True,
                },
            )

    def test_parity_engine_requires_the_exact_official_payload_receipt(self):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            cfg = runtime.profile(
                "ornith", mtp=6, pageable=True, engine=runtime.PARITY_ENGINE
            )
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
        receipt = {
            "version": runtime.PARITY_ENGINE,
            "sha256": runtime.PARITY_RELEASE_SHA256,
            "exe": runtime.PARITY_EXE,
            "exe_sha256": runtime.PARITY_EXE_SHA256,
        }
        with patch("backend_updates.installed", return_value=receipt) as installed:
            self.assertEqual(runtime.verify_engine(plan), runtime.PARITY_EXE_SHA256)
            installed.assert_called_once_with("llamacpp", runtime.PARITY_ENGINE)
        for change in (
            {"exe": BASE["exe"]},
            {"exe_sha256": "0" * 64},
            {"screen_selection": "empero"},
            {"artifact_kind": "other"},
        ):
            with self.assertRaisesRegex(RuntimeError, "Unreviewed"):
                runtime.verify_engine({**plan, **change})
        with patch(
            "backend_updates.installed", return_value={**receipt, "sha256": "0" * 64}
        ):
            with self.assertRaisesRegex(RuntimeError, "receipt differs"):
                runtime.verify_engine(plan)
        self.assertEqual(
            runtime.verify_engine({"engine_version": "b11988"}), runtime.EXE_SHA256
        )

    def test_ornith_variants_keep_precision_context_and_interactive_200mb_separate(
        self,
    ):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            for depth in (0, 2, 3, 4, 6):
                cfg = runtime.profile("ornith", mtp=depth)
                plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
                args = cfg["args"]
                self.assertEqual(
                    args[args.index("--spec-type") + 1],
                    "draft-mtp" if depth else "none",
                )
                self.assertEqual(plan["mtp_enabled"], bool(depth))
                self.assertEqual(plan["context_capacity"], 131072)
                if depth:
                    for flag in ("--spec-draft-type-k", "--spec-draft-type-v"):
                        self.assertEqual(args[args.index(flag) + 1], "q8_0")
                    self.assertEqual(
                        args[args.index("--spec-draft-sampling") + 1], "probabilistic"
                    )
            cfg = runtime.profile("ornith", interactive=True)
            session = managed.GuardedQwen(
                cfg, runtime.ORNITH_NATIVE, 19082, Mock(), "fixture-key"
            )
            self.assertEqual(session.family, "ornith9b")
            self.assertIsNone(session.guard_options["action_timeout"])
            self.assertFalse(session.guard_options["extra_startup_reserve"])
            self.assertEqual(
                session.guard_options["interactive_policy"]["ram_stop_bytes"],
                200_000_000,
            )
            self.assertTrue(session.guard_options["require_dedicated_vram_reserve"])
            self.assertEqual(session.output_root, assets.WORK / "runtime")
            with self.assertRaises(RuntimeError):
                runtime.profile("ornith", mtp=8)
            with self.assertRaises(RuntimeError):
                runtime.profile("empero", interactive=True)

    def test_template_mismatch_cannot_be_silently_used(self):
        metadata = {
            "general.architecture": "qwen35",
            "qwen35.context_length": 262144,
            "tokenizer.chat_template": "<tool_call><think>",
        }
        with self.assertRaisesRegex(RuntimeError, "embedded template differs"):
            runtime.verify_template("ornith", metadata)
        self.assertEqual(
            runtime.verify_template("empero", metadata)["source"],
            "embedded GGUF; no override",
        )
        metadata["qwen35.context_length"] = 65536
        with self.assertRaisesRegex(RuntimeError, "architecture/context"):
            runtime.verify_template("empero", metadata)

    def test_gpu_sampling_variant_is_explicit_and_does_not_change_weights_or_caches(
        self,
    ):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            plain = runtime.profile("ornith", mtp=2)
            candidate = runtime.profile("ornith", mtp=2, backend_sampling=True)
            self.assertEqual(candidate["args"], plain["args"] + ["--backend-sampling"])
            plan = runtime.runtime_plan(candidate, candidate["model_name"], 19082)
            self.assertTrue(plan["backend_sampling"])
            self.assertEqual(plan["model"]["quantization"], "Q8_0")
            self.assertEqual(plan["target_kv"], "q8_0")
            self.assertEqual(plan["context_capacity"], 131072)
            with self.assertRaises(RuntimeError):
                runtime.profile("ornith", mtp=8, backend_sampling=True)

    def test_changed_pageable_allocation_keeps_original_profiles_and_precision(self):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            original = runtime.profile("ornith", mtp=2)
            candidate = runtime.profile("ornith", mtp=2, pageable=True)
            self.assertEqual(
                candidate["args"],
                original["args"]
                + [
                    "--load-mode",
                    "none",
                    "--no-host",
                    "--cache-ram",
                    "0",
                    "--ctx-checkpoints",
                    "0",
                    "--log-verbosity",
                    "4",
                ],
            )
            plan = runtime.runtime_plan(candidate, candidate["model_name"], 19082)
            self.assertTrue(plan["pageable"])
            self.assertEqual(plan["model"]["quantization"], "Q8_0")
            self.assertEqual(plan["target_kv"], "q8_0")
            self.assertEqual(plan["context_capacity"], 131072)
            self.assertEqual(runtime.profile("ornith", mtp=2), original)
            self.assertEqual(
                runtime.profile_basename(candidate),
                "ornith-mtp2-pageable-q8-screen.json",
            )

    def test_smaller_physical_microbatch_does_not_reduce_context_or_quantization(self):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            cfg = runtime.profile(
                "ornith", mtp=6, backend_sampling=True, pageable=True, ubatch=32
            )
            plan = runtime.runtime_plan(cfg, cfg["model_name"], 19082)
            self.assertEqual(cfg["args"][cfg["args"].index("--ubatch-size") + 1], "32")
            self.assertEqual(plan["context_capacity"], 131072)
            self.assertEqual(plan["target_kv"], "q8_0")
            self.assertEqual(plan["model"]["quantization"], "Q8_0")
            self.assertEqual(plan["ubatch"], 32)
            self.assertTrue(cfg["model_name"].endswith("-pageable-u32"))
            self.assertEqual(
                runtime.profile_basename(cfg),
                "ornith-mtp6-gpu-sampling-pageable-u32-q8-screen.json",
            )
            with self.assertRaises(RuntimeError):
                runtime.profile("ornith", ubatch=16)

    def test_original_control_remains_unchanged_and_all_clones_pin_same_settings(self):
        original = copy.deepcopy(BASE)
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            for selection in ("empero", *assets.MODELS):
                cfg = runtime.profile(selection)
                native = runtime.pinned(selection)["model_id"]
                plan = runtime.runtime_plan(cfg, native, 19082)
                self.assertEqual(plan["context_capacity"], 131072)
                self.assertEqual(plan["target_kv"], "q8_0")
                self.assertEqual(
                    cfg["args"][cfg["args"].index("--device") + 1], "Vulkan0"
                )
                self.assertEqual(
                    plan["argv"][-6:],
                    ["--host", "127.0.0.1", "--port", "19082", "--alias", native],
                )
                for change in (
                    {"args": cfg["args"] + ["--ctx-size", "65536"]},
                    {"exe": "different.exe"},
                ):
                    with self.assertRaisesRegex(RuntimeError, "profile differs"):
                        runtime.runtime_plan({**cfg, **change}, native, 19082)
                with self.assertRaises(RuntimeError):
                    runtime.runtime_plan(cfg, native, 19083)
        self.assertEqual(BASE, original)
        self.assertNotIn("qwen_guard", BASE)

    def test_screen_uses_existing_strict_benchmark_policy_not_interactive_200mb(self):
        with patch.object(runtime, "baseline", side_effect=lambda: copy.deepcopy(BASE)):
            cfg = runtime.profile("empero")
            session = managed.GuardedQwen(
                cfg, runtime.CONTROL_ID, 19082, Mock(), "fixture-key"
            )
        self.assertEqual(session.family, "agentic9b")
        self.assertEqual(
            session.guard_options,
            {
                "action_timeout": 600,
                "extra_startup_reserve": True,
                "require_dedicated_vram_reserve": True,
                "limit_shared_gpu_growth": True,
            },
        )
        self.assertNotIn("interactive_physical_ram_floor_bytes", session.guard_options)
        self.assertEqual(session.snapshot()["kind"], runtime.KIND)
        self.assertEqual(session.plan["benchmark_guard"]["mode"], "agentic9b-screen-v1")
        self.assertEqual(session.output_root, assets.WORK / "runtime")


class FixtureTests(unittest.TestCase):
    def test_bounded_fixture_has_fail_closed_scope_and_wire_budget(self):
        with tempfile.TemporaryDirectory(prefix="bounded-native-") as directory:
            root = Path(directory)
            screen.fixture_config(
                root, {"registered-alias": "native-id"}, request_budget=10
            )
            config = json.loads((root / "opencode.json").read_text())
            code = (root / "goal-stub/index.js").read_text()
            self.assertIn("-opencode.goal", config["plugins"])
            self.assertIn("-opencode.config.mcp", config["plugins"])
            self.assertEqual(
                config["agents"]["build"]["permissions"][0],
                {"action": "*", "resource": "*", "effect": "deny"},
            )
            self.assertNotIn(
                "execute",
                [r["action"] for r in config["agents"]["build"]["permissions"]],
            )
            self.assertIn("if(sequence>=10)throw", code)
            self.assertIn("Native fixture Location/PWD mismatch", code)
            self.assertIn("e.input.command!=='python3 -B test_events.py'", code)
            self.assertIn("resolve(root,e.input.path??e.input.filePath??'')", code)
            self.assertNotIn("REQUEST_BUDGET", code)
            self.assertNotIn("ISOLATION", code)
        for budget in (0, 11, True):
            with self.assertRaises(ValueError):
                screen.fixture_config(Path("never-created"), request_budget=budget)

    def test_guard_evidence_uses_the_real_snapshot_report_field(self):
        with tempfile.TemporaryDirectory(
            prefix="agentic9b-guard-contract-"
        ) as directory:
            root = Path(directory)
            path = root / "runtime" / "owned" / "result.json"
            path.parent.mkdir(parents=True)
            path.write_text('{"retired":true}')
            with patch.object(assets, "WORK", root):
                self.assertEqual(
                    screen.guard_report({"report": str(path)}), {"retired": True}
                )
                with self.assertRaises(RuntimeError):
                    screen.guard_report({"output": str(path.parent)})
                with self.assertRaises(RuntimeError):
                    screen.guard_report(
                        {"report": str(root / "outside" / "result.json")}
                    )

    def test_recovery_requires_failure_before_edit_and_success_after_edit(self):
        def tool(name, output="", inputs=None):
            return {
                "type": "tool_use",
                "part": {
                    "tool": name,
                    "state": {
                        "status": "completed",
                        "input": inputs or {},
                        "output": output,
                    },
                },
            }

        fail = tool("shell", "AssertionError", {"command": "python3 -B test_events.py"})
        edit = tool("write", "", {"path": "events.py"})
        passed = tool(
            "shell", "EVENT_TESTS_PASSED", {"command": "python3 -B test_events.py"}
        )
        self.assertTrue(
            screen.assess_events([fail, edit, passed], "MARKER")[
                "failure_edit_pass_order"
            ]
        )
        self.assertFalse(
            screen.assess_events([edit, fail, passed], "MARKER")[
                "failure_edit_pass_order"
            ]
        )
        self.assertFalse(
            screen.assess_events([passed, fail, edit], "MARKER")[
                "failure_edit_pass_order"
            ]
        )
        self.assertFalse(
            screen.assess_events(
                [
                    {"type": "text", "part": {"text": "MARKER"}},
                    {"type": "text", "part": {"text": "not final marker"}},
                ],
                "MARKER",
            )["final_marker"]
        )

    def test_printed_tool_calls_cannot_satisfy_execution_gates(self):
        result = screen.assess_events(
            [
                {
                    "type": "text",
                    "part": {"text": "read shell patch EVENT_TESTS_PASSED MARKER"},
                }
            ],
            "MARKER",
        )
        self.assertFalse(result["read_marker"])
        self.assertFalse(result["edit_executed"])
        self.assertFalse(result["tests_executed"])

    def test_visible_and_independent_tests_accept_reference_and_catch_nonfinite_bug(
        self,
    ):
        with tempfile.TemporaryDirectory(prefix="agentic9b-cpu-fixture-") as directory:
            root = Path(directory)
            screen.seed_fixture(root, "PRIVATE_MARKER")
            (root / "events.py").write_text(REFERENCE)
            for code in (screen.TESTS, screen.INDEPENDENT):
                result = subprocess.run(
                    [sys.executable, "-B", "-c", code],
                    cwd=root,
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
            broken = REFERENCE.replace(" or not math.isfinite(elapsed)", "")
            (root / "events.py").write_text(broken)
            result = subprocess.run(
                [sys.executable, "-B", "-c", screen.INDEPENDENT],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=10,
            )
            self.assertNotEqual(result.returncode, 0)


class OrnithPerformanceTests(unittest.TestCase):
    def test_trimmed_draft_head_requires_native_copy_evidence_and_no_fallback(self):
        text = "I vsub_init: vocab_subset: 65536 of 248320 ids (the list plus the end-of-generation ids), 1 LM head(s), 0.10 s\n"
        self.assertTrue(
            performance.draft_vocab_evidence(text)["draft_subset_confirmed"]
        )
        self.assertFalse(performance.draft_vocab_evidence("")["draft_subset_confirmed"])
        self.assertFalse(
            performance.draft_vocab_evidence(
                text
                + "W vsub_init: vocab_subset: no LM head found, using the full LM head"
            )["draft_subset_confirmed"]
        )
        arms = self.arms()
        arms[1]["engine"] = runtime.VSUB_ENGINE
        with self.assertRaisesRegex(ValueError, "draft head"):
            performance.summarize(arms, 2)

    def test_instrumented_gpu_diagnostics_are_never_speed_acceptance(self):
        arms = self.arms()
        arms[1]["gpu_kernel"] = "profile"
        with self.assertRaisesRegex(ValueError, "Instrumented"):
            performance.summarize(arms, 2)
        arms = self.arms()
        arms[2]["profile"] = {"agentic9b_gpu_kernel": "profile"}
        with self.assertRaisesRegex(ValueError, "Instrumented"):
            performance.summarize(arms, 2)

    def test_gpu_timing_parser_preserves_all_complete_frames_and_excludes_tail(self):
        frame = "Vulkan Timings:\nMUL_MAT_VEC q8_0 m=1 n=1 k=32: 2 x 10 us = 20 us\nGATED_DELTA_NET: 1 x 5 us = 5 us\nTotal time: 25 us.\n"
        report = gpu_profile.parse_timings(
            frame + frame + "Vulkan Timings:\nGATED_DELTA_NET: 1 x 99 us = 99 us\n"
        )
        self.assertEqual(report["complete_print_frames"], 2)
        self.assertEqual(report["printed_instrumented_gpu_us"], 50)
        self.assertEqual(report["operations"][0]["calls"], 4)
        self.assertEqual(
            report["operations"][0]["share_of_printed_instrumented_gpu_time"], 0.8
        )
        self.assertFalse(report["qualified_speed_upgrade"])
        self.assertFalse(report["uninstrumented_wall_attribution"])

    def test_missing_inconsistent_or_invalid_gpu_frames_cannot_prove_a_hotspot(self):
        for text in (
            "",
            "Vulkan Timings:\nMUL: 1 x 1 us = 1 us\n",
            "Vulkan Timings:\nMUL: 1 x 1 us = 1 us\nTotal time: 5 us.\n",
            "Vulkan Timings:\nMUL: 0 x 1 us = 1 us\nTotal time: 1 us.\n",
        ):
            with self.assertRaises(ValueError):
                gpu_profile.parse_timings(text)

    def test_known_budget_gpu_conflict_is_rejected_before_any_runtime_action(self):
        for module, argv in (
            (
                performance,
                [
                    "ornith9b_performance.py",
                    "--run",
                    "--backend-sampling",
                    "--reasoning-budget",
                    "6144",
                ],
            ),
            (
                screen,
                [
                    "agentic9b_screen.py",
                    "--run",
                    "--model",
                    "ornith",
                    "--interactive",
                    "--backend-sampling",
                    "--reasoning-budget",
                    "6144",
                ],
            ),
        ):
            with (
                patch.object(sys, "argv", argv),
                patch.object(sys, "stderr", io.StringIO()),
                patch.object(module, "ControllerAPI") as api,
            ):
                with self.assertRaises(SystemExit) as raised:
                    module.main()
                self.assertEqual(raised.exception.code, 2)
                api.assert_not_called()

    def test_gpu_sampling_cannot_be_claimed_when_reasoning_budget_disables_it(self):
        initialized = "I llama_context: setting backend sampler for seq_id 0 (n = 10)\n"
        warning = "W common_sampler_init: backend sampling is not compatible with reasoning budget, disabling\n"
        self.assertTrue(
            performance.target_sampler_evidence(initialized)[
                "backend_sampling_not_disabled"
            ]
        )
        self.assertFalse(
            performance.target_sampler_evidence(initialized + warning)[
                "backend_sampling_not_disabled"
            ]
        )
        self.assertFalse(
            performance.target_sampler_evidence("")["backend_sampling_not_disabled"]
        )
        arms = self.arms()
        arms[1]["backend_sampling"] = True
        arms[1]["target_sampler_evidence"] = performance.target_sampler_evidence(
            initialized + warning
        )
        with self.assertRaisesRegex(ValueError, "GPU sampling"):
            performance.summarize(arms, 2)

    def test_positive_thinking_budget_preserves_total_cap_and_is_ornith_only(self):
        body = {
            "max_tokens": 8192,
            "temperature": 0.6,
            "chat_template_kwargs": {"enable_thinking": True},
        }
        result = with_ornith_reasoning_budget(
            body, "ornith-1.5-9b-q8_0-agentic-screen", "coding-thinking", 4096
        )
        self.assertEqual(result, {**body, "reasoning_budget_tokens": 4096})
        self.assertNotIn("reasoning_budget_tokens", body)
        self.assertEqual(
            with_ornith_reasoning_budget(
                body, "ornith-1.5-9b-q8_0-agentic-screen", "coding-thinking", 6144
            )["reasoning_budget_tokens"],
            6144,
        )
        self.assertIs(
            with_ornith_reasoning_budget(body, "other", "coding-thinking", None), body
        )
        for model, budget in [
            ("other", 4096),
            ("ornith-1.5-9b-q8_0-agentic-screen", 0),
        ]:
            with self.assertRaises(RuntimeError):
                with_ornith_reasoning_budget(body, model, "coding-thinking", budget)

    def arms(self, candidate_rate=110):
        output = []
        for at, depth in enumerate((0, 2, 2, 0)):
            rate = candidate_rate if depth else 80
            rows = [
                {
                    "correct": True,
                    "finish": "stop",
                    "request_id": f"arm{at}-{i}",
                    "wall_seconds": 20,
                    "repeat": i + 1,
                    "task": "code-explicit",
                    "mode": "coding-thinking",
                    "sampling": {"temperature": 0.6},
                    "prompt_sha256": "same",
                    "max_tokens_requested": 8192,
                    "occupied_prompt_depth_requested": 0,
                    "usage": {"completion_tokens": 1000, "prompt_tokens": 300},
                    "timings": {
                        "predicted_n": 1000,
                        "predicted_ms": 999000 / rate,
                        "predicted_per_second": rate,
                        "draft_n": 200 if depth else 0,
                        "draft_n_accepted": 100 if depth else 0,
                    },
                }
                for i in range(2)
            ]
            output.append(
                {"mtp": depth, "retired": True, "guard_clean": True, "rows": rows}
            )
        return output

    def test_100tps_requires_complete_matched_correct_natural_evidence(self):
        report = performance.summarize(self.arms(), 2)
        self.assertTrue(report["owner_100tps_target_met"])
        self.assertTrue(report["speed_improvement_qualified"])
        self.assertFalse(report["occupied_near128k_qualified"])
        self.assertFalse(report["automatic_promotion"])
        self.assertAlmostEqual(
            report["variants"]["2"]["pooled_reasoning_inclusive_decode_tps"], 110
        )
        self.assertFalse(
            performance.summarize(self.arms(99), 2)["owner_100tps_target_met"]
        )
        self.assertFalse(
            performance.summarize(self.arms(110), 2, 120)["declared_target_met"]
        )
        self.assertTrue(
            performance.summarize(self.arms(121), 2, 120)["declared_target_met"]
        )

    def test_wrong_reused_truncated_or_unretired_evidence_never_qualifies(self):
        changes = [
            lambda a: a[1]["rows"][0].update(correct=False),
            lambda a: a[1]["rows"][0].update(finish="length"),
            lambda a: a[1]["rows"][0].update(request_id=a[0]["rows"][0]["request_id"]),
            lambda a: a[1].update(retired=False),
            lambda a: a[1]["rows"][0]["timings"].update(draft_n_accepted=0),
            lambda a: a[1]["rows"][0]["usage"].update(completion_tokens=999),
            lambda a: a[1]["rows"][0].update(prompt_sha256="different"),
        ]
        for change in changes:
            with self.subTest(change=change):
                arms = self.arms()
                change(arms)
                with self.assertRaises(ValueError):
                    performance.summarize(arms, 2)

    def test_faster_candidate_must_be_compared_with_the_current_incumbent(self):
        arms = self.arms(120)
        for i, arm in enumerate(arms):
            arm["mtp"] = 2
            arm["variant"] = "mtp2-gpu-sampling" if i in (1, 2) else "mtp2-incumbent"
            for row in arm["rows"]:
                row["timings"].update(draft_n=200, draft_n_accepted=100)
                if i in (0, 3):
                    row["timings"].update(predicted_ms=9990, predicted_per_second=100)
        report = performance.summarize(arms, 2)
        self.assertEqual(report["control_variant"], "mtp2-incumbent")
        self.assertAlmostEqual(report["pooled_gain"], 0.2)
        self.assertTrue(report["owner_100tps_target_met"])
        self.assertTrue(report["speed_improvement_qualified"])


if __name__ == "__main__":
    unittest.main()
