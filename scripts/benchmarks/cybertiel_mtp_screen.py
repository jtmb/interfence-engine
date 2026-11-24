"""Compare draft lengths on the installed CyberTiel artifact under the allocation guard."""

import argparse
import datetime
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path

from qwen36_performance_screen import guard, perform
from cybertiel_model import NATIVE, RUNTIME_MANIFEST, RUNTIME_MANIFEST_SHA256, build_plan, profile


def repack_loader():
    root = RUNTIME_MANIFEST.parent / "repack-candidate"
    raw = RUNTIME_MANIFEST.read_bytes()
    if hashlib.sha256(raw).hexdigest() != RUNTIME_MANIFEST_SHA256:
        raise RuntimeError("Base runtime manifest differs")
    expected = {item["name"]: item["sha256"] for item in json.loads(raw)["files"]}
    expected["llama.dll"] = "918d508e2f6e8227c47536cfae514ad58e365ec0ba70de50af4f762ba8530224"
    if {path.name for path in root.iterdir()} != set(expected) | {"candidate-manifest.json"}:
        raise RuntimeError("Repack candidate runtime inventory differs")
    for name, digest in expected.items():
        path = root / name
        if path.resolve().parent != root.resolve() or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise RuntimeError(f"Repack candidate runtime file differs: {name}")
    return str(root / "llama-server.exe")


def verify_code(path):
    # Keep the frozen assertions intact. The prompt permits Python's any().
    source = (Path(__file__).parent / "verifiers" / "verify_intervals_v2.py").read_text()
    anchor = "'isinstance':isinstance"
    if source.count(anchor) != 1:
        raise RuntimeError("Frozen verifier allowlist changed")
    source = source.replace(anchor, anchor + ",'any':any")
    return subprocess.run([sys.executable, "-I", "-B", "-c", source, str(path)],
                          capture_output=True, text=True, timeout=5,
                          creationflags=subprocess.CREATE_NO_WINDOW)


def summarize(results):
    by_variant = {}
    for variant in ("baseline", "candidate"):
        rows = [row for arm in results if arm["variant"] == variant
                for row in arm["measurements"]]
        rates = [row["timings"]["predicted_per_second"] for row in rows]
        elapsed = sum(row["timings"]["predicted_ms"] for row in rows)
        tokens = sum(row["timings"]["predicted_n"] - 1 for row in rows)
        if not all(math.isfinite(rate) and rate > 0 for rate in rates) or elapsed <= 0 or tokens <= 0:
            raise RuntimeError("Missing or invalid native decode timings")
        by_variant[variant] = {
            "engine_decode_tps": rates,
            "pooled_decode_tps": tokens * 1000 / elapsed,
            "correct": sum(row["correct"] for row in rows),
            "requests": len(rows),
            "mean_wall_seconds": sum(row["wall_seconds"] for row in rows) / len(rows),
        }
    paired = []
    pairs = [(results[0], results[1])]
    if len(results) == 4:
        pairs.append((results[3], results[2]))
    for baseline, trial in pairs:
        for a, b in zip(baseline["measurements"], trial["measurements"], strict=True):
            if (a["task"], a["repeat"], a["prompt_sha256"]) != (b["task"], b["repeat"], b["prompt_sha256"]):
                raise RuntimeError("Compared requests differ")
            paired.append(b["timings"]["predicted_per_second"] / a["timings"]["predicted_per_second"])
    return {"profiles": by_variant, "paired_ratios": paired,
            "paired_geometric_gain": math.exp(sum(map(math.log, paired)) / len(paired)) - 1,
            "pooled_gain": by_variant["candidate"]["pooled_decode_tps"] / by_variant["baseline"]["pooled_decode_tps"] - 1}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    trial = parser.add_mutually_exclusive_group()
    trial.add_argument("--candidate", type=int, choices=(2, 4))
    trial.add_argument("--draft-confidence-floor", choices=("0.15", "0.30", "0.50"))
    trial.add_argument("--grouped-expert-cache", action="store_true",
                       help="Pilot 15 fully CPU-resident expert groups with a 256 MiB GPU cache")
    trial.add_argument("--grouped-experts", action="store_true",
                       help="Pilot 14 complete CPU expert groups with no GPU expert cache")
    trial.add_argument("--decode-threads", type=int, choices=(6, 12),
                       help="Vary CPU decode workers while keeping prefill threads fixed")
    trial.add_argument("--repack", action="store_true",
                       help="Try the native CPU weight layout with the current mapped loader")
    parser.add_argument("--quick-screen", action="store_true",
                        help="One matched pair to reject slow candidates before full comparison")
    args = parser.parse_args()
    installed = Path(r"D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json")
    if json.loads(installed.read_text(encoding="utf-8-sig")) != profile():
        raise RuntimeError("Installed profile differs from the reviewed control")
    control = build_plan()
    index = control["argv"].index("--spec-draft-n-max") + 1
    if control["argv"][index] != "3":
        raise RuntimeError("Expected MTP3 control")
    candidate = list(control["argv"])
    if args.draft_confidence_floor is not None:
        floor_index = candidate.index("--spec-draft-p-min") + 1
        if float(candidate[floor_index]) != 0:
            raise RuntimeError("Expected zero confidence floor in the control")
        candidate[floor_index] = args.draft_confidence_floor
        label = "mtp3-pmin" + args.draft_confidence_floor
    elif args.grouped_expert_cache or args.grouped_experts:
        # A complete CPU expert group keeps all of its projections on one device.
        groups = 15 if args.grouped_expert_cache else 14
        placement_index = candidate.index("--override-tensor") + 1
        layers = "|".join(map(str, range(groups)))
        candidate[placement_index] = rf"^blk\.({layers})\.ffn_(gate|up|down)_exps\.weight$=CPU"
        label = f"mtp3-cpu-experts{groups}"
        if args.grouped_expert_cache:
            candidate += ["--moe-cache-mib", "256"]
            label += "-cache256mib"
    elif args.decode_threads is not None:
        threads_index = candidate.index("--threads") + 1
        if candidate[threads_index] != "8":
            raise RuntimeError("Expected eight decode threads in the control")
        candidate[threads_index] = str(args.decode_threads)
        label = f"mtp3-decode-threads{args.decode_threads}"
    elif args.repack:
        candidate[candidate.index("--no-repack")] = "--repack"
        control["exe"] = repack_loader()
        control["loader_patch"] = "Pinned abb76ab38: Vulkan-only 16 MiB chunks, whole tensors to CPU_REPACK"
        control["trial_loader_manifest"] = str(Path(control["exe"]).parent / "candidate-manifest.json")
        label = "mtp3-cpu-repack-vulkan-chunk-fix"
    else:
        candidate[index] = str(args.candidate or 4)
        label = "mtp" + candidate[index]
    stamp = datetime.datetime.now().astimezone()
    root = guard.ROOT.parents[1] / stamp.date().isoformat()
    run_kind = "quick-screen" if args.quick_screen else "screen"
    root /= stamp.strftime("%Y-%m-%d_%H%M%S") + f"_cybertiel-mtp3-vs-{label}-{run_kind}"
    results = []
    order = ("baseline", "candidate") if args.quick_screen else ("baseline", "candidate", "candidate", "baseline")
    for position, variant in enumerate(order, 1):
        argv = candidate if variant == "candidate" else control["argv"]
        arm_label = label if variant == "candidate" else "mtp3"
        plan = {**control, "argv": list(argv), "port": guard.PORT}
        if variant == "candidate" and args.repack:
            # Repacking can temporarily retain both mapped and packed CPU weights.
            if guard.psutil.virtual_memory().available < 20 * guard.GIB:
                raise RuntimeError("Repack pilot needs 20 GiB available before launch")
        if variant == "candidate" and args.grouped_expert_cache:
            plan["placement_source"] = "15 complete CPU expert groups with a 256 MiB GPU expert cache"
        elif variant == "candidate" and args.grouped_experts:
            plan["placement_source"] = "14 complete CPU expert groups without a GPU expert cache"
        guard.preflight(plan)
        output = root / f"{position:02d}-{arm_label}"
        output.mkdir(parents=True, exist_ok=False)
        env = {**os.environ, **plan["environment_overrides"]}

        def run_cases():
            cases = []
            for task, mode in (("json", "greedy"), ("code-explicit", "coding-thinking")):
                case = output / task
                case.mkdir()
                cases.extend(perform(case, NATIVE, 1 if args.quick_screen else 2, 0,
                                     task=task, mode=mode, port=guard.PORT,
                                     code_verifier=verify_code))
                if args.quick_screen and variant == "candidate" and task == "json":
                    baseline_json = results[0]["measurements"][0]
                    candidate_json = cases[0]
                    if (candidate_json["timings"]["predicted_per_second"]
                            < baseline_json["timings"]["predicted_per_second"] / 2
                            and candidate_json["wall_seconds"] > baseline_json["wall_seconds"] * 1.5):
                        break
            return cases

        print(f"Guarded arm {position}: {arm_label} ({output})", flush=True)
        report = guard.run_guard(plan, output, ready_action=run_cases,
                                 action_timeout=600, environment=env)
        if (report["status"] != "bounded_inference_completed" or not report["retired"]
                or report.get("retirement_error")):
            raise RuntimeError(f"Arm {position} did not qualify: {report.get('reason', report['status'])}")
        results.append({"position": position, "variant": variant, "label": arm_label,
                        "measurements": report["action"]["result"],
                        "host_extrema": report["host_extrema"]})
        (root / "comparison.json").write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    summary = {"candidate": label, "quick_screen": args.quick_screen,
               "eligible_for_promotion": False}
    if args.quick_screen and len(results[-1]["measurements"]) == 1:
        summary["reason"] = "Early rejection: JSON decode below half the baseline and wall time over 1.5x"
    else:
        summary.update(summarize(results))
    (root / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
