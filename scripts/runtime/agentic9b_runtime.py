"""Pinned 9B comparison profiles; never alters the installed interactive control."""

import copy
import hashlib
import json
from pathlib import Path

import agentic9b_models as assets

KIND = "agentic9b-q8-screen-v1"
ORNITH_KIND = "ornith9b-conservative-v1"
ORNITH_NATIVE = "ornith-1.5-9b-q8_0-llamacpp"
ORNITH_SCREEN_VARIANTS = (
    (0, False),
    (2, False),
    (3, False),
    (4, False),
    (6, False),
    (2, True),
    (3, True),
    (4, True),
    (6, True),
)
CONTROL_ID = "empero-qwen3.8-9b-q8_0-agentic-screen"
CONTROL_PROFILE = assets.ROOT / "profiles/model-library-2026-11-09/qwen9b-q8.json"
CONTROL_PROFILE_SHA256 = (
    "6f89cab60e6053c5381f807cdedd128b1530c59a5b98f9cf4841cce8d2c70c7f"
)
EXE_SHA256 = "da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036"
PARITY_ENGINE = "b12177"
PARITY_EXE = str(
    assets.ROOT / "backend-updates/llamacpp/b12177/payload/llama-server.exe"
)
PARITY_EXE_SHA256 = "bdf07e9f84716f48c86753bc0363aa23865f7724ffc612fcba6696083ddc768d"
PARITY_RELEASE_SHA256 = (
    "84f0a856431ba9c97eb73a03601f68ce3d509d0eda010ca30a71d3243124ac32"
)
MSVC_ENGINE = "b12177-msvc"
ENGINE_VERSIONS = ("b11988", PARITY_ENGINE, MSVC_ENGINE)
GPU_ENVIRONMENTS = {
    "auto": {},
    "mmq": {"GGML_VK_DISABLE_MMVQ": "1"},
    # Timestamp queries add synchronization: diagnostic evidence, never TPS acceptance.
    "profile": {"GGML_VK_PERF_LOGGER": "1", "GGML_VK_PERF_LOGGER_FREQUENCY": "128"},
}
MSVC_EXE = str(
    assets.ROOT / "backend-updates/llamacpp/b12177-msvc/payload/llama-server.exe"
)
MSVC_EXE_SHA256 = "44ae13970facdeb36e63634416478cba2dd1ff8964dddc01ba992c91ab8fbc30"
MSVC_BUNDLE_SHA256 = "b45cdea39d0d5514b51ace553ca4fb4662f81fec4dfc82c7d38354d9678b547a"
VSUB_ENGINE = "b12177-vsub"
ENGINE_VERSIONS = (*ENGINE_VERSIONS, VSUB_ENGINE)
VSUB_EXE = str(
    assets.ROOT / "backend-updates/llamacpp/b12177-vsub/payload/llama-server.exe"
)
VSUB_EXE_SHA256 = "2921f9bf94813dc7bbe9a8c385d54ec93523830db92e56c19c020a9ae7a886ef"
VSUB_BUNDLE_SHA256 = "4667b9081d89a7ceb747f694778cd16f066b48ca5b47751cc418f7206b38b1e6"
VSUB_FILE = str(assets.WORK / "draft-vocab-inputs-v1/vocab65536.json")
VSUB_SHA256 = "9d460d0db9f8832b215f67ec4d76ecea799202febfb0cda9fa0cf771e44068e6"
VSUB_COMMIT = "6c01da6278ab6c69ed67d9124806b50d2b299ba7"
VSUB_PATCH = "632d8e3106d867de7775a59322c19312b4ff476d"
LINKED_ENGINE = "b12177-vsub-linked"
LINKED_EXE = str(
    assets.ROOT / "backend-updates/llamacpp/b12177-vsub-linked/payload/llama-server.exe"
)
LINKED_BUNDLE_SHA256 = (
    "5a74465e157f626f5f7376d75507a895c006fa3ceb661d832a347ca2b71aecc8"
)
ENGINE_VERSIONS = (*ENGINE_VERSIONS, LINKED_ENGINE)
CHUNKED_ENGINE = "b12177-vsub-chunked"
CHUNKED_EXE = str(
    assets.ROOT
    / "backend-updates/llamacpp/b12177-vsub-chunked/payload/llama-server.exe"
)
CHUNKED_BUNDLE_SHA256 = (
    "a1f40197867349baf67cd4de1f7010d6bbfb87852a38c5bf2827c4aa4d04b3b7"
)
CHUNKED_SOURCE_SHA256 = (
    "8c492d912c799f9772b9ccaac989dd246df264b298dc148f90c7094bde35ec82"
)
ENGINE_VERSIONS = (*ENGINE_VERSIONS, CHUNKED_ENGINE)
BUDGET_ENGINE = "b12177-vsub-budget"
BUDGET_EXE = str(
    assets.ROOT / "backend-updates/llamacpp/b12177-vsub-budget/payload/llama-server.exe"
)
BUDGET_EXE_SHA256 = "6e97e18219f7fcc68d54c8809a53ce0dda9a4d09384dd1bfc0c5e9403ee709c4"
BUDGET_BUNDLE_SHA256 = (
    "0cebce4cd0172c43b40aff96c47b3b457d9f03d0a72bced3f9500ef8e7b4cd86"
)
BUDGET_PATCH_HEAD = "067b416473039ec76e7196ee19727b5ac1b85b21"
BUDGET_PATCH_SHA256 = "4e8044c2b23b2c5f73a1087f28556710722b409a199cac078f6fb0c7dae9d6db"
ENGINE_VERSIONS = (*ENGINE_VERSIONS, BUDGET_ENGINE)
DRAFT_ENGINE_PINS = {
    VSUB_ENGINE: (VSUB_EXE, VSUB_BUNDLE_SHA256, VSUB_EXE_SHA256),
    LINKED_ENGINE: (LINKED_EXE, LINKED_BUNDLE_SHA256, VSUB_EXE_SHA256),
    CHUNKED_ENGINE: (CHUNKED_EXE, CHUNKED_BUNDLE_SHA256, VSUB_EXE_SHA256),
    BUDGET_ENGINE: (BUDGET_EXE, BUDGET_BUNDLE_SHA256, BUDGET_EXE_SHA256),
}
DRAFT_VOCAB_ENGINES = tuple(DRAFT_ENGINE_PINS)
ORNITH_TEMPLATE_SHA256 = (
    "f55f52930aa8bf44ab5cb85f99370fcc3c56e9a85640b812086d5330bce5d86b"
)
ORNITH_PUBLISHER_TEMPLATE = {
    "url": "https://huggingface.co/ornith-ai/Ornith-1.5-9B/resolve/489cb97981b8654bcfcf30ce1f94ed1b62e07b53/chat_template.jinja",
    "sha256": "9dd2fbd270feaa1fbef2d4f634d7887c9c506e3bde140f8e7351c8944e8fd235",
    "bytes": 7593,
}


def verify_template(selection, metadata):
    template = metadata.get("tokenizer.chat_template")
    if (
        metadata.get("general.architecture") != "qwen35"
        or metadata.get("qwen35.context_length", 0) < 131072
    ):
        raise RuntimeError("Unexpected GGUF architecture/context; no registration")
    if (
        not isinstance(template, str)
        or "<tool_call>" not in template
        or "<think>" not in template
    ):
        raise RuntimeError(
            "Native GGUF tool/thinking template unavailable; review required"
        )
    digest = hashlib.sha256(template.encode()).hexdigest()
    if selection == "ornith" and digest != ORNITH_TEMPLATE_SHA256:
        raise RuntimeError(
            "Reviewed Ornith embedded template differs; no silent override"
        )
    return {
        "source": "embedded GGUF; no override",
        "sha256": digest,
        "publisher_exact_match": False if selection == "ornith" else None,
        "review": (
            "Pinned publisher syntax retained for normal tool turns; embedded Unsloth fixes merge initial "
            "system/developer messages, skip unsupported roles, tolerate missing/nonmapping tool arguments, "
            "and omit the no-user guard. CPU render checks are not native inference acceptance."
            if selection == "ornith"
            else "Pinned full artifact, native tool/thinking template; qualification pending"
        ),
    }


def pinned(selection):
    if selection != "empero":
        return assets.identity(selection)
    return {
        "model_id": CONTROL_ID,
        "path": str(
            assets.LIBRARY / "empero-ai/Qwen3.8-9B-Distill-GGUF/Qwen3.8-9B-Q8_0.gguf"
        ),
        "bytes": 9786060096,
        "sha256": "79ca5d342a07922f2bbf38c8d892a79a3c8620c65feaf4b1c66b7830ae724db8",
    }


def baseline():
    data = CONTROL_PROFILE.read_bytes()
    if hashlib.sha256(data).hexdigest() != CONTROL_PROFILE_SHA256:
        raise RuntimeError("Original 9B control profile differs; preserved")
    cfg = json.loads(data)
    if (
        cfg.get("engine") != "llamacpp"
        or cfg.get("exe_sha256") != EXE_SHA256
        or cfg.get("qwen_guard")
    ):
        raise RuntimeError("Unexpected 9B control runtime")
    return cfg


def profile(
    selection,
    *,
    mtp=0,
    interactive=False,
    backend_sampling=False,
    pageable=False,
    ubatch=256,
    engine="b11988",
    draft_sampling="probabilistic",
    gpu_kernel="auto",
    full_draft_head=False,
):
    if (
        type(mtp) is not int
        or type(interactive) is not bool
        or type(backend_sampling) is not bool
        or type(pageable) is not bool
        or type(ubatch) is not int
        or ubatch not in (32, 128, 256)
        or type(full_draft_head) is not bool
        or (full_draft_head and engine != BUDGET_ENGINE)
        or (mtp, backend_sampling) not in ORNITH_SCREEN_VARIANTS
        or engine not in ENGINE_VERSIONS
        or draft_sampling not in ("probabilistic", "greedy")
        or (
            draft_sampling == "greedy"
            and (
                selection not in ("ornith", "ornith_uncensored")
                or not mtp
                or engine not in (PARITY_ENGINE, MSVC_ENGINE, *DRAFT_VOCAB_ENGINES)
            )
        )
        or gpu_kernel not in GPU_ENVIRONMENTS
        or (gpu_kernel != "auto" and (selection != "ornith" or engine != MSVC_ENGINE))
        or (
            gpu_kernel == "profile"
            and (
                interactive
                or mtp != 3
                or not backend_sampling
                or not pageable
                or ubatch != 128
                or draft_sampling != "greedy"
            )
        )
        or (
            engine in DRAFT_VOCAB_ENGINES
            and (
                selection != "ornith"
                or interactive
                or (
                    mtp != 3
                    and not (
                        engine == BUDGET_ENGINE
                        and mtp == 0
                        and full_draft_head
                        and not backend_sampling
                    )
                )
                or (not backend_sampling and engine != BUDGET_ENGINE)
                or not pageable
                or ubatch != 128
                or draft_sampling != ("probabilistic" if mtp == 0 else "greedy")
                or gpu_kernel != "auto"
            )
        )
    ):
        raise RuntimeError("Unreviewed Ornith profile variant")
    if selection not in ("ornith", "ornith_uncensored") and (
        interactive or pageable or ubatch != 256 or engine != "b11988"
    ):
        raise RuntimeError("Variants are Ornith-only")
    cfg = copy.deepcopy(baseline())
    item = pinned(selection)
    args = cfg["args"]
    if args.count("-m") != 1:
        raise RuntimeError("Ambiguous baseline model path")
    args[args.index("-m") + 1] = item["path"]
    if "--device" in args:
        raise RuntimeError("Unexpected existing explicit device")
    args.extend(["--device", "Vulkan0"])
    cfg.update(
        model_name=item["model_id"], qwen_guard=KIND, agentic9b_selection=selection
    )
    if selection in ("ornith", "ornith_uncensored"):
        # Explicit no-draft control. Nonzero variants use the same integrated
        # verified NextN weights, not a second model or reduced cache/context.
        args.extend(["--spec-type", "draft-mtp" if mtp else "none"])
        if mtp:
            args.extend(
                [
                    "--spec-draft-n-max",
                    str(mtp),
                    "--spec-draft-n-min",
                    "0",
                    "--spec-draft-p-min",
                    "0",
                    "--spec-draft-ngl",
                    "99",
                    "--spec-draft-device",
                    "Vulkan0",
                    "--spec-draft-type-k",
                    "q8_0",
                    "--spec-draft-type-v",
                    "q8_0",
                    "--spec-draft-sampling",
                    draft_sampling,
                    "--spec-draft-n-ubatch",
                    "32",
                ]
            )
            cfg.update(
                agentic9b_mtp=mtp, model_name=item["model_id"] + "-mtp" + str(mtp)
            )
        if backend_sampling:
            args.append("--backend-sampling")
            cfg.update(
                agentic9b_backend_sampling=True,
                model_name=cfg["model_name"] + "-gpu-sampling",
            )
        if interactive:
            cfg.update(
                model_name=(
                    ORNITH_NATIVE if selection == "ornith" else item["model_id"]
                ),
                qwen_guard=ORNITH_KIND,
                agentic9b_mode="interactive",
            )
        if pageable:
            args.extend(
                [
                    "--load-mode",
                    "none",
                    "--no-host",
                    "--cache-ram",
                    "0",
                    "--ctx-checkpoints",
                    "0",
                    "--log-verbosity",
                    "4",
                ]
            )
            cfg.update(
                agentic9b_pageable=True, model_name=cfg["model_name"] + "-pageable"
            )
        if ubatch != 256:
            if args.count("--ubatch-size") != 1:
                raise RuntimeError("Ambiguous physical microbatch")
            args[args.index("--ubatch-size") + 1] = str(ubatch)
            cfg.update(
                agentic9b_ubatch=ubatch,
                model_name=cfg["model_name"] + "-u" + str(ubatch),
            )
        if engine != "b11988":
            cfg.update(
                exe=DRAFT_ENGINE_PINS[engine][0]
                if engine in DRAFT_VOCAB_ENGINES
                else MSVC_EXE
                if engine == MSVC_ENGINE
                else PARITY_EXE,
                exe_sha256=DRAFT_ENGINE_PINS[engine][2]
                if engine in DRAFT_VOCAB_ENGINES
                else MSVC_EXE_SHA256
                if engine == MSVC_ENGINE
                else PARITY_EXE_SHA256,
                agentic9b_engine=engine,
                model_name=cfg["model_name"] + "-" + engine,
            )
            if engine in DRAFT_VOCAB_ENGINES and not full_draft_head:
                args.extend(["--spec-draft-vocab", VSUB_FILE])
        if draft_sampling != "probabilistic":
            cfg.update(
                agentic9b_draft_sampling=draft_sampling,
                model_name=cfg["model_name"] + "-greedy-draft",
            )
        if gpu_kernel != "auto":
            cfg.update(
                agentic9b_gpu_kernel=gpu_kernel,
                model_name=cfg["model_name"]
                + ("-gpu-profile" if gpu_kernel == "profile" else "-mmq"),
            )
        if full_draft_head:
            cfg.update(
                agentic9b_full_draft_head=True,
                model_name=cfg["model_name"] + "-full-head",
            )
    return cfg


def profile_basename(cfg):
    return (
        cfg["agentic9b_selection"]
        + ("-mtp" + str(cfg["agentic9b_mtp"]) if cfg.get("agentic9b_mtp") else "")
        + ("-gpu-sampling" if cfg.get("agentic9b_backend_sampling") else "")
        + ("-pageable" if cfg.get("agentic9b_pageable") else "")
        + ("-u" + str(cfg["agentic9b_ubatch"]) if cfg.get("agentic9b_ubatch") else "")
        + ("-" + cfg["agentic9b_engine"] if cfg.get("agentic9b_engine") else "")
        + ("-greedy-draft" if cfg.get("agentic9b_draft_sampling") == "greedy" else "")
        + (
            "-mmq"
            if cfg.get("agentic9b_gpu_kernel") == "mmq"
            else "-gpu-profile"
            if cfg.get("agentic9b_gpu_kernel") == "profile"
            else ""
        )
        + ("-full-head" if cfg.get("agentic9b_full_draft_head") else "")
        + "-q8-"
        + ("interactive" if cfg.get("agentic9b_mode") == "interactive" else "screen")
        + ".json"
    )


def runtime_plan(config, model, port):
    selection = config.get("agentic9b_selection")
    if selection not in ("empero", *assets.MODELS) or port != 19082:
        raise RuntimeError("Unreviewed 9B screen selection/binding")
    mtp = config.get("agentic9b_mtp", 0)
    interactive = config.get("agentic9b_mode") == "interactive"
    backend_sampling = config.get("agentic9b_backend_sampling", False)
    pageable = config.get("agentic9b_pageable", False)
    ubatch = config.get("agentic9b_ubatch", 256)
    engine = config.get("agentic9b_engine", "b11988")
    draft_sampling = config.get("agentic9b_draft_sampling", "probabilistic")
    gpu_kernel = config.get("agentic9b_gpu_kernel", "auto")
    full_head = config.get("agentic9b_full_draft_head", False)
    expected = profile(
        selection,
        mtp=mtp,
        interactive=interactive,
        backend_sampling=backend_sampling,
        pageable=pageable,
        ubatch=ubatch,
        engine=engine,
        draft_sampling=draft_sampling,
        gpu_kernel=gpu_kernel,
        full_draft_head=full_head,
    )
    item = pinned(selection)
    if model != expected["model_name"] or config != expected:
        raise RuntimeError("Pinned 9B screen profile differs")
    plan = {
        "artifact_kind": ORNITH_KIND if interactive else KIND,
        "screen_selection": selection,
        "exe": config["exe"],
        "argv": list(config["args"])
        + ["--host", "127.0.0.1", "--port", str(port), "--alias", model],
        "port": port,
        "model": {
            "path": item["path"],
            "bytes": item["bytes"],
            "sha256": item["sha256"],
            "quantization": "Q8_0",
        },
        "mtp_enabled": bool(mtp),
        "mtp_depth": mtp,
        "interactive": interactive,
        "backend_sampling": backend_sampling,
        "pageable": pageable,
        "ubatch": ubatch,
        "engine_version": engine,
        "exe_sha256": config["exe_sha256"],
        "draft_sampling": draft_sampling,
        "gpu_kernel": gpu_kernel,
        "environment_overrides": dict(GPU_ENVIRONMENTS[gpu_kernel]),
        "full_draft_head": full_head,
        "context_capacity": 131072,
        "target_kv": "q8_0",
        "text_only": True,
        "hard_ram_floor_bytes": 4 * 2**30,
        "early_stop_bytes": 5 * 2**30,
        "purpose": "Explicit bounded matched 9B agentic screen; no interactive control change",
        "profile_args_sha256": hashlib.sha256(
            json.dumps(config["args"]).encode()
        ).hexdigest(),
    }
    if engine in DRAFT_VOCAB_ENGINES and not full_head:
        plan["draft_vocab_subset"] = {
            "path": VSUB_FILE,
            "sha256": VSUB_SHA256,
            "rows": 65536,
            "target_full_vocabulary": 248320,
            "target_weights_unchanged": True,
        }
    return plan


def verify_engine(plan):
    """Only Ornith may select this exact, independently owned official engine."""
    engine = plan.get("engine_version", "b11988")
    if engine == "b11988":
        return EXE_SHA256
    if engine in DRAFT_VOCAB_ENGINES:
        exe, bundle, digest = DRAFT_ENGINE_PINS[engine]
        if (
            plan.get("screen_selection") != "ornith"
            or plan.get("artifact_kind") != KIND
            or plan.get("exe") != exe
            or plan.get("exe_sha256") != digest
        ):
            raise RuntimeError("Unreviewed source-built Ornith draft-vocab engine")
        from backend_updates import installed

        info = installed("llamacpp", engine)
        if (
            (
                info.get("version"),
                info.get("exe"),
                info.get("exe_sha256"),
                info.get("source_commit"),
                info.get("patch_head"),
            )
            != (engine, exe, digest, VSUB_COMMIT, VSUB_PATCH)
            or not info.get("native_cpu_fixture_passed")
            or hashlib.sha256(
                json.dumps(
                    info.get("files", {}), sort_keys=True, separators=(",", ":")
                ).encode()
            ).hexdigest()
            != bundle
            or (
                engine in (LINKED_ENGINE, CHUNKED_ENGINE, BUDGET_ENGINE)
                and info.get("vulkan_registration") != "linked ggml_backend_vk_reg"
            )
            or (
                engine in (CHUNKED_ENGINE, BUDGET_ENGINE)
                and (
                    info.get("draft_head_copy_max_bytes") != 8 * 2**20
                    or info.get("chunked_source_sha256") != CHUNKED_SOURCE_SHA256
                    or not info.get("cross_chunk_cpu_fixture_passed")
                )
            )
            or (
                engine == BUDGET_ENGINE
                and (
                    info.get("gpu_budget_patch_head") != BUDGET_PATCH_HEAD
                    or info.get("gpu_budget_patch_sha256") != BUDGET_PATCH_SHA256
                    or not info.get("reasoning_and_forced_budget_cpu_tests_passed")
                )
            )
        ):
            raise RuntimeError(
                "Pinned source-built draft-vocab dependency/provenance differs"
            )
        data = Path(VSUB_FILE).read_bytes()
        if hashlib.sha256(data).hexdigest() != VSUB_SHA256:
            raise RuntimeError("Frozen independent draft vocabulary changed")
        return digest
    exe, digest = (
        (MSVC_EXE, MSVC_EXE_SHA256)
        if engine == MSVC_ENGINE
        else (PARITY_EXE, PARITY_EXE_SHA256)
    )
    if (
        engine not in (PARITY_ENGINE, MSVC_ENGINE)
        or plan.get("screen_selection") not in ("ornith", "ornith_uncensored")
        or plan.get("artifact_kind") not in (KIND, ORNITH_KIND)
        or plan.get("exe") != exe
        or plan.get("exe_sha256") != digest
    ):
        raise RuntimeError("Unreviewed Ornith parity executable")
    from backend_updates import installed

    info = installed("llamacpp", engine)
    if (info.get("version"), info.get("exe"), info.get("exe_sha256")) != (
        engine,
        exe,
        digest,
    ):
        raise RuntimeError("Official Ornith parity-engine receipt differs")
    if engine == PARITY_ENGINE and info.get("sha256") != PARITY_RELEASE_SHA256:
        raise RuntimeError("Official Ornith parity-engine receipt differs")
    if (
        engine == MSVC_ENGINE
        and hashlib.sha256(
            json.dumps(
                info.get("files", {}), sort_keys=True, separators=(",", ":")
            ).encode()
        ).hexdigest()
        != MSVC_BUNDLE_SHA256
    ):
        raise RuntimeError("Pinned MSVC native dependency bundle differs")
    return digest


def environment_for_plan(plan, environment):
    mode = plan.get("gpu_kernel", "auto")
    expected = GPU_ENVIRONMENTS.get(mode)
    if (
        expected is None
        or plan.get("environment_overrides", {}) != expected
        or (
            mode != "auto"
            and (
                plan.get("screen_selection") != "ornith"
                or plan.get("engine_version") != MSVC_ENGINE
            )
        )
        or (mode == "profile" and plan.get("interactive"))
    ):
        raise RuntimeError("Unreviewed Ornith GPU-kernel environment")
    inherited = {
        k: v
        for k, v in environment.items()
        if k.startswith(("GGML_VK_", "GGML_VULKAN_", "LLAMA_ATTN_"))
    }
    if any(k not in expected or expected[k] != v for k, v in inherited.items()):
        raise RuntimeError("Inherited unreviewed GPU-kernel override; preserved")
    return {**environment, **expected}


def verify_artifact(plan):
    item = pinned(plan["screen_selection"])
    model = plan["model"]
    path = Path(item["path"])
    if (
        any(model.get(key) != item[key] for key in ("path", "bytes", "sha256"))
        or path.stat().st_size != item["bytes"]
    ):
        raise RuntimeError("Pinned 9B screen artifact differs")
    if not path.resolve().is_relative_to(assets.LIBRARY.resolve()):
        raise RuntimeError("9B artifact outside owned library")
    selection = plan["screen_selection"]
    if selection == "empero":
        rows = json.loads(
            (assets.ROOT / "model-library/2026-11-09-isolation/assets.json").read_text()
        )
        receipt = next(
            (row for row in rows if row.get("destination") == item["path"]), None
        )
        if not receipt or (receipt.get("bytes"), receipt.get("sha256")) != (
            item["bytes"],
            item["sha256"],
        ):
            raise RuntimeError("Control isolation verification unavailable")
        if path.stat().st_mtime_ns != receipt["mtime_ns"]:
            raise RuntimeError("Control changed since verification")
    else:
        receipt = json.loads(
            (assets.WORK / (selection + "-acquisition.json")).read_text()
        )
        if receipt.get("state") != "verified" or any(
            receipt.get(key) != item[key]
            for key in ("path", "bytes", "sha256", "revision")
        ):
            raise RuntimeError("Candidate full-file verification unavailable")
        if path.stat().st_mtime_ns != receipt.get("mtime_ns"):
            raise RuntimeError("Candidate changed since verification")
    if plan["context_capacity"] != 131072 or plan["target_kv"] != "q8_0":
        raise RuntimeError("9B screen context/cache differs")
    cfg = profile(
        selection,
        mtp=plan.get("mtp_depth", 0),
        interactive=plan.get("interactive", False),
        backend_sampling=plan.get("backend_sampling", False),
        pageable=plan.get("pageable", False),
        ubatch=plan.get("ubatch", 256),
        engine=plan.get("engine_version", "b11988"),
        draft_sampling=plan.get("draft_sampling", "probabilistic"),
        gpu_kernel=plan.get("gpu_kernel", "auto"),
        full_draft_head=plan.get("full_draft_head", False),
    )
    expected = runtime_plan(cfg, cfg["model_name"], 19082)
    for key in (
        "argv",
        "exe",
        "model",
        "context_capacity",
        "target_kv",
        "mtp_enabled",
        "mtp_depth",
        "interactive",
        "backend_sampling",
        "pageable",
        "ubatch",
        "artifact_kind",
        "engine_version",
        "exe_sha256",
        "draft_sampling",
        "gpu_kernel",
        "environment_overrides",
        "draft_vocab_subset",
        "full_draft_head",
    ):
        if plan.get(key) != expected.get(key):
            raise RuntimeError("Pinned native 9B allocation differs: " + key)
    verify_engine(plan)
    if plan.get("mtp_enabled"):
        header = json.loads(
            (assets.WORK / ("headers/" + selection + ".json")).read_text()
        )
        meta = header["metadata"]
        names = {tensor["name"] for tensor in header["tensors"]}
        required = {
            "blk.32.nextn." + name + ".weight"
            for name in ("eh_proj", "enorm", "hnorm", "shared_head_norm")
        }
        if (
            meta.get("qwen35.nextn_predict_layers") != 1
            or meta.get("qwen35.block_count") != 33
            or not required.issubset(names)
            or header.get("verified_artifact_sha256") != item["sha256"]
        ):
            raise RuntimeError("Verified integrated Ornith NextN tensors unavailable")
    return True
