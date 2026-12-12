"""Matched AB/BA qualification driver for the IHM Qwen4 backend (predeclared, screening runner per position).

Positions run in the order A, B, B, A: two matched pairs, AB then BA. Each position is a fresh,
guarded `ihm_screen` run with the same profile, prompts, repeat count, quiet-window admission
and environment. Only the engine package differs between arms. Nothing is promoted automatically.

Decision rule (predeclared in docs/benchmarks/results/2026-12-12_ihm-qualification.md):
- the candidate qualifies at a depth tier when every answer in every candidate position is correct
  with a natural stop, no position is guard-stopped, and pooled decode is at least 30 tok/s in
  every candidate position;
- the candidate is a speed improvement over the control only with at least 5% pooled and
  paired-geometric decode improvement across the complete matched set.
"""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ihm_screen  # noqa: E402

ORDER = ("A", "B", "B", "A")


def pooled(rows):
    rows = [r for r in rows if r.get("predicted_ms")]
    if not rows:
        return None
    return sum(r["predicted_n"] for r in rows) / sum(r["predicted_ms"] for r in rows) * 1000


def analyse(positions, target=30.0):
    """Per-position and per-arm results plus the predeclared decisions."""
    out = {"positions": [], "arms": {}}
    for index, (arm, report) in enumerate(positions):
        rows = report.get("prompts", [])
        out["positions"].append({
            "position": index + 1, "arm": arm, "run_id": report.get("run_id"),
            "stopped": bool(report.get("stopped_by_guard")) or bool(report.get("error")) or bool(report.get("refused")),
            "all_correct": bool(rows) and all(r["correct"] and r.get("finish") == "stop" for r in rows),
            "pooled_decode_tps": pooled(rows),
            "rows": [{k: r.get(k) for k in ("prompt", "repeat", "finish", "correct", "prompt_n", "prefill_tps",
                                            "predicted_n", "decode_tps")} for r in rows],
            "load_s": report.get("load_s"), "min_available_mib": (report.get("min_available_bytes") or 0) // 2**20,
            "admission_available_mib": (report.get("admission_available_bytes") or 0) // 2**20,
            "residency_adjustments": (report.get("residency") or {}).get("verified_adjustments"),
        })
    for arm in ("A", "B"):
        mine = [p for p in out["positions"] if p["arm"] == arm]
        rows = [r for (a, rep) in positions if a == arm for r in rep.get("prompts", [])]
        out["arms"][arm] = {"pooled_decode_tps": pooled(rows), "positions": len(mine),
                            "all_correct": all(p["all_correct"] for p in mine),
                            "any_stopped": any(p["stopped"] for p in mine)}
    # paired geometric ratio over matched (pair, prompt, repeat) decode rates
    pairs = [(0, 1), (3, 2)]  # (A, B) indices of pair 1 (AB) and pair 2 (BA)
    ratios = []
    for a_index, b_index in pairs:
        a_rows = {(r["prompt"], r["repeat"]): r for r in positions[a_index][1].get("prompts", [])}
        for r in positions[b_index][1].get("prompts", []):
            match = a_rows.get((r["prompt"], r["repeat"]))
            if match and match.get("decode_tps") and r.get("decode_tps"):
                ratios.append(r["decode_tps"] / match["decode_tps"])
    out["paired_geometric_ratio_b_over_a"] = math.exp(sum(map(math.log, ratios)) / len(ratios)) if ratios else None
    b, a = out["arms"]["B"], out["arms"]["A"]
    candidate = [p for p in out["positions"] if p["arm"] == "B"]
    out["decision"] = {
        "candidate_qualifies_at_target": (bool(candidate) and all(p["all_correct"] and not p["stopped"] and
                                                                 (p["pooled_decode_tps"] or 0) >= target
                                                                 for p in candidate)),
        "candidate_improves_on_control": (not a["any_stopped"] and not b["any_stopped"]
                                          and a["pooled_decode_tps"] and b["pooled_decode_tps"]
                                          and b["pooled_decode_tps"] >= 1.05 * a["pooled_decode_tps"]
                                          and (out["paired_geometric_ratio_b_over_a"] or 0) >= 1.05),
        "target_tps": target,
    }
    return out


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--name", required=True)
    p.add_argument("--exe-a", required=True, type=Path, help="control engine llama-server.exe")
    p.add_argument("--exe-b", required=True, type=Path, help="candidate engine llama-server.exe")
    p.add_argument("--model", required=True, type=Path)
    p.add_argument("--repeat", type=int, default=3)
    p.add_argument("--recall-tokens", type=int, default=4000)
    p.add_argument("--wait-quiet-minutes", type=float, default=90)
    p.add_argument("--admit-ram-mib", type=int, default=6500)
    p.add_argument("--residency", action="store_true",
                   help="attach the saved-policy owned working-set control to every position (both arms)")
    p.add_argument("server_args", nargs=argparse.REMAINDER)
    a = p.parse_args(argv)
    exes = {"A": a.exe_a, "B": a.exe_b}
    positions = []
    for index, arm in enumerate(ORDER):
        args = ["--name", f"{a.name}-p{index + 1}-{arm}", "--exe", str(exes[arm]), "--model", str(a.model),
                "--ctx", "131072", "--prompts", "arith,code", "--recall-tokens", str(a.recall_tokens),
                "--repeat", str(a.repeat), "--wait-quiet-minutes", str(a.wait_quiet_minutes),
                "--admit-ram-mib", str(a.admit_ram_mib), "--request-timeout", "1800",
                *(["--residency"] if a.residency else []), *a.server_args]
        try:
            report = ihm_screen.main(args)
        except SystemExit as exc:
            report = {"refused": str(exc), "prompts": []}
        positions.append((arm, report))
    result = analyse(positions)
    print(json.dumps({"arms": result["arms"], "paired_geometric_ratio_b_over_a": result["paired_geometric_ratio_b_over_a"],
                      "decision": result["decision"],
                      "positions": [{k: p[k] for k in ("position", "arm", "run_id", "stopped", "all_correct",
                                                       "pooled_decode_tps", "admission_available_mib",
                                                       "residency_adjustments")} for p in result["positions"]]}, indent=2))
    return result


if __name__ == "__main__":
    main()
