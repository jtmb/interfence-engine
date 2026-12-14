"""Measure short and sustained pelican decode through the owned controller."""

import argparse
import base64
import datetime as dt
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
from artifact_root import ensure_owned_root, require_owned


PROMPT = "Generate an SVG of a pelican riding a bicycle"
MODEL = "ornith-1.0-9b-q4-k-m-cuda-128k"
CONTROLLER = "http://127.0.0.1:8082"
GPU_FIELDS = (
    "timestamp,pstate,temperature.gpu,power.draw,clocks.sm,clocks.mem,"
    "utilization.gpu,utilization.memory,memory.used,pcie.link.gen.current,"
    "pcie.link.width.current"
)
SVG = "{http://www.w3.org/2000/svg}"
SHORT_TOKEN_LIMIT = 128
FULL_TOKEN_LIMIT = 8192


def toronto_now():
    try:
        return dt.datetime.now(ZoneInfo("America/Toronto"))
    except ZoneInfoNotFoundError:
        if os.name != "nt":
            raise
        stamp = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-Command",
             "[TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTimeOffset]::UtcNow,"
             "'Eastern Standard Time').ToString('o')"], text=True,
        )
        return dt.datetime.fromisoformat(stamp.strip())


def controller(key, route, body=None):
    data = json.dumps(body).encode() if body is not None else None
    request = urllib.request.Request(
        CONTROLLER + route, data=data,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    return urllib.request.urlopen(request, timeout=600)


def status(key):
    with controller(key, "/v1/status") as response:
        value = json.load(response)
    return {field: value.get(field) for field in (
        "loaded", "loaded_model", "activity", "transition", "last_error", "load_memory_guard",
    )}


def verified_svg(text):
    match = re.fullmatch(r"\s*```svg\s*\n(.*?)\n```\s*", text, re.DOTALL)
    markup = match[1] if match else text
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", markup, re.IGNORECASE):
        return None
    try:
        root = ET.fromstring(markup)
    except ET.ParseError:
        return None
    if root.tag != SVG + "svg" or not any(
        node.tag in {SVG + name for name in ("path", "circle", "ellipse", "polygon", "line")}
        for node in root.iter()
    ):
        return None
    return markup


def messages(response, stream):
    if not stream:
        yield json.load(response)
        return
    for line in response:
        if not line.startswith(b"data:"):
            continue
        event = line.removeprefix(b"data:").strip()
        if event == b"[DONE]":
            return
        yield json.loads(event)
    raise RuntimeError("Streaming response did not end with [DONE]")


def measure(key, body, run_dir, label):
    content, reasoning = [], []
    timing = {}
    result = {"request": body, "started": toronto_now().isoformat(), "finish_reason": None}
    error = None
    began = time.perf_counter()
    try:
        with (run_dir / f"{label}-events.jsonl").open("x", encoding="utf-8") as events:
            with controller(key, "/v1/chat/completions", body) as response:
                for event in messages(response, body["stream"]):
                    elapsed = time.perf_counter() - began
                    events.write(json.dumps({"elapsed_s": elapsed, "event": event}) + "\n")
                    if event.get("error"):
                        raise RuntimeError("Controller returned an error event")
                    result["response_id"] = event.get("id") or result.get("response_id")
                    timing = event.get("timings") or timing
                    for choice in event.get("choices", ()):
                        result["finish_reason"] = choice.get("finish_reason") or result["finish_reason"]
                        delta = choice.get("delta") or choice.get("message") or {}
                        if text := delta.get("reasoning_content") or delta.get("reasoning"):
                            if body["stream"]:
                                result.setdefault("first_reasoning_s", elapsed)
                            reasoning.append(text)
                        if text := delta.get("content"):
                            if body["stream"]:
                                result.setdefault("first_content_s", elapsed)
                            content.append(text)
    except Exception as exc:
        error = exc
    elapsed = time.perf_counter() - began
    answer = "".join(content)
    thought = "".join(reasoning)
    markup = verified_svg(answer)
    if error is None:
        if not timing or not result.get("response_id") or not result["finish_reason"]:
            error = RuntimeError(f"Incomplete benchmark evidence for {label}")
        elif body["max_tokens"] == FULL_TOKEN_LIMIT and (
            result["finish_reason"] != "stop" or markup is None
        ):
            error = RuntimeError(f"{label} did not produce a naturally stopped, well-formed SVG")
    result.update({
        "elapsed_s": elapsed, "timings": timing, "content": answer, "reasoning": thought,
        "svg_well_formed": markup is not None,
        "completed_svg": error is None and markup is not None and result["finish_reason"] == "stop",
    })
    if error is not None:
        result["error"] = str(error)
    if markup is not None:
        # Only extract the original markup from model-written Markdown fencing.
        svg = markup.encode("utf-8")
        (run_dir / f"{label}.svg").write_bytes(svg)
        encoded = base64.b64encode(svg).decode("ascii")
        (run_dir / f"{label}.html").write_text(
            '<meta charset="utf-8"><title>Pelican decode capture</title>'
            f'<img alt="Untouched model SVG" src="data:image/svg+xml;base64,{encoded}">',
            encoding="utf-8",
        )
    (run_dir / f"{label}.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    summary = {name: value for name, value in result.items() if name not in ("content", "reasoning")}
    print(json.dumps({"position": label, **summary}), flush=True)
    if error is not None:
        raise error


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--name", required=True)
    parser.add_argument("--order", choices=("baseline", "reverse"), default="baseline")
    parser.add_argument("--backend-sampling", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", args.name):
        parser.error("Use a lowercase hyphenated run name")
    key = args.key_file.read_text(encoding="utf-8-sig").strip()
    before = status(key)
    if (before["loaded"] is not True or before["loaded_model"] != MODEL
            or before["transition"] is not None or before["activity"]["in_flight"] != 0):
        raise RuntimeError("Benchmark requires the installed Ornith backend loaded and idle")
    now = toronto_now()
    root = ensure_owned_root()
    run_dir = require_owned(root / "nvidia-1660ti" / now.strftime(f"%Y-%m-%d_%H%M%S_{args.name}"))
    run_dir.mkdir(parents=True)
    (run_dir / "before.json").write_text(json.dumps(before, indent=2), encoding="utf-8")
    print(f"Evidence: {run_dir}", flush=True)
    cases = [("short-stream", True, SHORT_TOKEN_LIMIT), ("full-stream", True, FULL_TOKEN_LIMIT),
             ("full-nonstream", False, FULL_TOKEN_LIMIT)]
    if args.order == "reverse":
        cases.reverse()
    try:
        with (run_dir / "gpu.csv").open("xb") as gpu_log:
            with subprocess.Popen(
                ["nvidia-smi", f"--query-gpu={GPU_FIELDS}", "--format=csv", "-lms", "500"],
                stdout=gpu_log, stderr=subprocess.STDOUT,
            ) as telemetry:
                try:
                    for label, stream, limit in cases:
                        if telemetry.poll() is not None:
                            raise RuntimeError("NVIDIA telemetry collection stopped")
                        body = {
                            "model": MODEL, "messages": [{"role": "user", "content": PROMPT}],
                            "stream": stream, "max_tokens": limit, "seed": 42, "cache_prompt": False,
                        }
                        if args.backend_sampling:
                            body["backend_sampling"] = True
                        measure(key, body, run_dir, label)
                finally:
                    if telemetry.poll() is None:
                        telemetry.terminate()
    finally:
        after = status(key)
        (run_dir / "after.json").write_text(json.dumps(after, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
