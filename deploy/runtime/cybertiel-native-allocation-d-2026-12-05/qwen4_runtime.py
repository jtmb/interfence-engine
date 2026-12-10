"""Pinned Qwen4-35B-A3B (qwen4exp) interactive profile.

One official engine (llama.cpp b13024, Windows Vulkan), the published Q4_K_M
shards, a fitted expert split and no speculative draft.

Two measured decisions shape this profile, both recorded in
docs/operations/2026-12-06-qwen4-install.md:

- The 11 GiB per-layer-embedding (PLE) n-gram table stays resident in RAM
  (`--load-mode none`, `--lazy-mode off`); leaving it file-backed costs an order
  of magnitude of prefill.
- The Qwen4 MTP head is a *separate* 1.9 GiB sidecar GGUF, unlike CyberTiel's
  integrated NextN block. Running it three times per step costs more than the
  drafts save, so speculative decoding is off. With it on the same placement
  measured 22.6 tok/s; off it measures 48.8 tok/s.

Nothing here is a benchmark or a speed acceptance.
"""

import hashlib
import json
from pathlib import Path

KIND = "qwen4-35b-a3b-v1"
SELECTION = "qwen4"
MODEL_ID = "qwen4-35b-a3b-q4_k_m-llamacpp-b13024-vulkan"
QUANTIZATION = "Q4_K_M"
CONTEXT = 131072
CPU_EXPERT_LAYERS = 15
UBATCH = 256

ROOT = Path(r"D:\Codex\strata")
MODEL_DIR = Path(r"F:\Strata-data\models\ggml-org\Qwen4-35B-A3B-GGUF")
RECEIPT = MODEL_DIR / "acquisition.json"
ENGINE_DIR = ROOT / "backend-updates/llamacpp/b13024-vulkan"
EXE = ENGINE_DIR / "llama-server.exe"
EXE_SHA256 = "0a354d21b0fe7077695ce5d23e1cca0a90db6022e5c4e9446c52eb1558363c7f"
BUNDLE_SHA256 = "7d4e1355cd5dc27b71af9733d341d071163393da564a91e93cd3be2f9d74d5e6"
ENGINE_VERSION = "b13024-vulkan"
ENGINE_FILES = (
    "llama-server.exe",
    "llama-server-impl.dll",
    "llama.dll",
    "llama-common.dll",
    "ggml-vulkan.dll",
    "ggml.dll",
    "ggml-base.dll",
    "mtmd.dll",
)
REVISION = "main@2026-12-04"

MODEL_FILES = (
    (
        "Qwen4-35B-A3B-Q4_K_M-00001-of-00003.gguf",
        10948032,
        "3541f3a49fa532033534566924d059f408365636fb0bb7e43743e3a1868e972c",
    ),
    (
        "Qwen4-35B-A3B-Q4_K_M-00002-of-00003.gguf",
        27989660224,
        "5adee87dac6970b651dae0221d822f8ffbe99f3dbd49b9f654c750ae091a0634",
    ),
    (
        "Qwen4-35B-A3B-Q4_K_M-00003-of-00003.gguf",
        4897230240,
        "70d8ede707bb6c36bdd91c3d728b76378e61a991177cdcc7b65bee70dde5f5e7",
    ),
    (
        "mtp-Qwen4-35B-A3B-Q8_0.gguf",
        2006806176,
        "665a2bdff3350c3fece326cb27c93d181ef1a24eeaf7490cc07b9127714ab0e4",
    ),
    (
        "mmproj-Qwen4-35B-A3B-Q8_0.gguf",
        614194208,
        "a9a7a9f782a7865bf7df063814d0c7914d4c726979c397f9bcad7bd8a79cc491",
    ),
)
SHARDS = MODEL_FILES[:3]
MTP_FILE = MODEL_FILES[3]
MMPROJ_FILE = MODEL_FILES[4]


def model_path(name):
    return MODEL_DIR / name


def expert_override(layers=CPU_EXPERT_LAYERS):
    """Keep the PLE table and the first layers' gate/up experts on the CPU.

    This is the CyberTiel placement pattern: only the gate/up projections leave
    the GPU, the down projection stays, and the token graph keeps one CPU split
    instead of one per offloaded layer.
    """
    if type(layers) is not int or not 0 <= layers <= 40:
        raise RuntimeError("Unreviewed Qwen4 expert split")
    blocks = "|".join(str(index) for index in range(layers))
    return (
        "per_layer_token_embd.weight=CPU,"
        "^blk\\.(" + blocks + r")\.ffn_(gate|up)_exps\.weight$=CPU"
    )


def build_args(layers=CPU_EXPERT_LAYERS, ubatch=UBATCH):
    return [
        "-m",
        str(model_path(SHARDS[0][0])),
        "--ctx-size",
        str(CONTEXT),
        "--parallel",
        "1",
        "--n-gpu-layers",
        "99",
        "--flash-attn",
        "on",
        "--cache-type-k",
        "q8_0",
        "--cache-type-v",
        "q8_0",
        "--batch-size",
        "1024",
        "--ubatch-size",
        str(ubatch),
        "--threads",
        "12",
        "--threads-batch",
        "12",
        "--jinja",
        "--temp",
        "0.6",
        "--top-p",
        "0.95",
        "--top-k",
        "20",
        "--repeat-penalty",
        "1",
        "--presence-penalty",
        "0",
        "--no-context-shift",
        "--device",
        "Vulkan0",
        "--fit",
        "off",
        "--override-tensor",
        expert_override(layers),
        "--spec-type",
        "none",
        "--backend-sampling",
        "--lazy-mode",
        "off",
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


def profile(*, layers=CPU_EXPERT_LAYERS, ubatch=UBATCH):
    if ubatch not in (128, 256):
        raise RuntimeError("Unreviewed Qwen4 microbatch")
    return {
        "engine": "llamacpp",
        "exe": str(EXE),
        "exe_sha256": EXE_SHA256,
        "model_name": MODEL_ID,
        "args": build_args(layers, ubatch),
        "qwen_guard": KIND,
        "qwen4_selection": SELECTION,
        "qwen4_cpu_expert_layers": layers,
        "qwen4_ubatch": ubatch,
        "qwen4_engine": ENGINE_VERSION,
        "qwen4_backend_sampling": True,
        "qwen4_speculative": "none",
        "qwen4_mode": "interactive",
    }


def runtime_plan(config, model, port):
    if config.get("qwen4_selection") != SELECTION or port != 19082:
        raise RuntimeError("Unreviewed Qwen4 selection/binding")
    layers = config.get("qwen4_cpu_expert_layers", CPU_EXPERT_LAYERS)
    ubatch = config.get("qwen4_ubatch", UBATCH)
    expected = profile(layers=layers, ubatch=ubatch)
    if config != expected:
        raise RuntimeError("Pinned Qwen4 profile differs")
    if model != expected["model_name"]:
        raise RuntimeError("Qwen4 alias differs from the reviewed profile")
    return {
        "artifact_kind": KIND,
        "screen_selection": SELECTION,
        "exe": config["exe"],
        "argv": list(config["args"])
        + ["--host", "127.0.0.1", "--port", str(port), "--alias", model],
        "port": port,
        "model": {
            "path": str(model_path(SHARDS[0][0])),
            "bytes": SHARDS[0][1],
            "sha256": SHARDS[0][2],
            "quantization": QUANTIZATION,
            "shards": [
                {"path": str(model_path(name)), "bytes": size, "sha256": digest}
                for name, size, digest in MODEL_FILES
            ],
        },
        "mtp_enabled": False,
        "mtp_depth": 0,
        "mtp_sidecar": {
            "path": str(model_path(MTP_FILE[0])),
            "bytes": MTP_FILE[1],
            "sha256": MTP_FILE[2],
            "loaded": False,
        },
        "vision_projector": {
            "path": str(model_path(MMPROJ_FILE[0])),
            "bytes": MMPROJ_FILE[1],
            "sha256": MMPROJ_FILE[2],
            "loaded": False,
        },
        "interactive": True,
        "backend_sampling": True,
        "pageable": False,
        "ubatch": ubatch,
        "cpu_expert_layers": layers,
        "expert_override": expert_override(layers),
        "engine_version": ENGINE_VERSION,
        "exe_sha256": config["exe_sha256"],
        "draft_sampling": "none",
        "gpu_kernel": "auto",
        "environment_overrides": {},
        "context_capacity": CONTEXT,
        "target_kv": "q8_0",
        "text_only": True,
        "hard_ram_floor_bytes": 4 * 2**30,
        "early_stop_bytes": 5 * 2**30,
        "purpose": "Managed interactive Qwen4-35B-A3B; not a performance benchmark",
        "profile_args_sha256": hashlib.sha256(
            json.dumps(config["args"]).encode()
        ).hexdigest(),
    }


def verify_engine(plan):
    if (
        plan.get("engine_version") != ENGINE_VERSION
        or plan.get("exe") != str(EXE)
        or plan.get("exe_sha256") != EXE_SHA256
    ):
        raise RuntimeError("Unreviewed Qwen4 engine")
    files = {}
    for name in ENGINE_FILES:
        path = ENGINE_DIR / name
        if not path.is_file():
            raise RuntimeError("Qwen4 engine file is missing: " + name)
        files[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    if files["llama-server.exe"] != EXE_SHA256:
        raise RuntimeError("Qwen4 engine executable differs")
    if (
        hashlib.sha256(
            json.dumps(files, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        != BUNDLE_SHA256
    ):
        raise RuntimeError("Qwen4 engine bundle differs")
    return EXE_SHA256


def verify_artifact(plan):
    if plan.get("artifact_kind") != KIND:
        raise RuntimeError("Unreviewed Qwen4 artifact kind")
    if plan.get("context_capacity") != CONTEXT or plan.get("target_kv") != "q8_0":
        raise RuntimeError("Qwen4 context/cache differs")
    if plan.get("mtp_enabled") or plan.get("mtp_depth"):
        raise RuntimeError("Qwen4 speculative decoding is not part of this profile")
    receipt = json.loads(RECEIPT.read_text("utf-8"))
    if receipt.get("state") != "verified":
        raise RuntimeError("Qwen4 acquisition verification unavailable")
    recorded = {row["name"]: row for row in receipt.get("files", [])}
    if set(recorded) != {name for name, _, _ in MODEL_FILES}:
        raise RuntimeError("Qwen4 acquisition receipt file set differs")
    for name, size, digest in MODEL_FILES:
        row = recorded[name]
        path = model_path(name)
        if (row.get("bytes"), row.get("sha256"), row.get("revision")) != (
            size,
            digest,
            REVISION,
        ):
            raise RuntimeError("Qwen4 acquisition receipt differs: " + name)
        if path.stat().st_size != size:
            raise RuntimeError("Qwen4 artifact size differs: " + name)
        if path.stat().st_mtime_ns != row.get("mtime_ns"):
            raise RuntimeError("Qwen4 artifact changed since verification: " + name)
    header = json.loads((MODEL_DIR / "header-shard1.json").read_text("utf-8"))
    meta = header["metadata"]
    if (
        meta.get("general.architecture") != "qwen4exp"
        or meta.get("qwen4exp.block_count") != 40
        or meta.get("qwen4exp.context_length", 0) < CONTEXT
        or meta.get("qwen4exp.expert_count") != 256
        or header.get("verified_artifact_sha256") != SHARDS[0][2]
    ):
        raise RuntimeError("Qwen4 architecture header differs")
    expected = runtime_plan(profile(), profile()["model_name"], 19082)
    for key in (
        "argv",
        "exe",
        "model",
        "context_capacity",
        "target_kv",
        "mtp_enabled",
        "mtp_depth",
        "mtp_sidecar",
        "interactive",
        "backend_sampling",
        "ubatch",
        "cpu_expert_layers",
        "expert_override",
        "artifact_kind",
        "engine_version",
        "exe_sha256",
        "draft_sampling",
        "environment_overrides",
    ):
        if plan.get(key) != expected.get(key):
            raise RuntimeError("Pinned Qwen4 allocation differs: " + key)
    verify_engine(plan)
    return True


def environment_for_plan(plan, environment):
    if plan.get("environment_overrides") != {}:
        raise RuntimeError("Unreviewed Qwen4 process environment")
    inherited = {
        k: v
        for k, v in environment.items()
        if k.startswith(("GGML_VK_", "GGML_VULKAN_", "LLAMA_ATTN_"))
    }
    if inherited:
        raise RuntimeError("Inherited unreviewed GPU-kernel override; preserved")
    return dict(environment)


def profile_basename(cfg):
    return (
        SELECTION
        + "-gpu-sampling-cpu"
        + str(cfg.get("qwen4_cpu_expert_layers", CPU_EXPERT_LAYERS))
        + "gu-u"
        + str(cfg.get("qwen4_ubatch", UBATCH))
        + "-"
        + str(cfg.get("qwen4_engine", ENGINE_VERSION))
        + "-q4_k_m-interactive.json"
    )
