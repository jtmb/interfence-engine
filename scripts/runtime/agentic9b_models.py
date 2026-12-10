"""Pinned, explicit acquisition for the owner-authorized 9B agent comparison."""

import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(r"D:\Codex\strata")
WORK = ROOT / "model-setup/2026-11-09-agentic9b"
LIBRARY = Path(r"F:\Strata-data\models")
GENERATED_ESTIMATE = 2 * 2**30
MODELS = {
    "ornith": {
        "repository": "ornith-ai/Ornith-1.5-9B-GGUF",
        "revision": "abdd624b12ebf020b767fff532ff44fe552b28c3",
        "file": "Ornith-1.5-9B-Q8_0.gguf",
        "bytes": 9786060384,
        "sha256": "22086870b009dbe9815ee752c48a82de930118a7c5ce5599590892ae03b8b010",
        "model_id": "ornith-1.5-9b-q8_0-agentic-screen",
        "license": "mit",
        "card": "https://huggingface.co/ornith-ai/Ornith-1.5-9B",
    },
    "qwopus": {
        "repository": "Jackrong/Qwopus3.5-9B-Coder-GGUF",
        "revision": "0a758aadac96f341f2f6554a615040e5d39a6e38",
        "file": "Qwopus3.5-9B-coder-Exp-Q8_0.gguf",
        "bytes": 9527503840,
        "sha256": "1fb4a8bd2b5f0680c0ddc866d1bb1e9b70c0c43132480bc14b0d1612210d8f51",
        "model_id": "qwopus3.5-9b-coder-q8_0-agentic-screen",
        "license": "apache-2.0",
        "card": "https://huggingface.co/Jackrong/Qwopus3.5-9B-Coder",
    },
    "ornith_uncensored": {
        "repository": "OBLITERATUS/Ornith-1.5-9B-OBLITERATED",
        "revision": "82df4702cc5e716cf7573a8942fee28ae8f65088",
        "file": "Ornith-1.5-9B-OBLITERATED-Q8_0.gguf",
        "bytes": 9786060064,
        "sha256": "e632573df9285acbceac28293ca19d95ffdbd108c05f39d54604d7f97ea4330c",
        "model_id": "ornith-1.5-9b-uncensored-q8_0-llamacpp",
        "license": "apache-2.0",
        "card": "https://huggingface.co/OBLITERATUS/Ornith-1.5-9B-OBLITERATED",
    },
}


def digest(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


class HuggingFaceRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, url):
        parsed = urllib.parse.urlsplit(url)
        host = parsed.hostname or ""
        if parsed.scheme != "https" or not (
            host == "huggingface.co"
            or host.endswith(".huggingface.co")
            or host.endswith(".hf.co")
        ):
            raise RuntimeError("Model download redirect left Hugging Face HTTPS hosts")
        return super().redirect_request(request, fp, code, message, headers, url)


def open_url(url, headers=None):
    context = ssl.create_default_context()
    try:
        import certifi

        context.load_verify_locations(certifi.where())
    except ImportError:
        pass
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}),
        urllib.request.HTTPSHandler(context=context),
        HuggingFaceRedirect(),
    )
    return opener.open(
        urllib.request.Request(
            url,
            headers={"User-Agent": "veyra-agentic9b-acquisition", **(headers or {})},
        ),
        timeout=90,
    )


def identity(selection):
    item = MODELS[selection]
    return {
        **item,
        "path": str(LIBRARY / item["repository"] / item["file"]),
        "owner": "Owner-authorized 2026-11-09 9B agentic coding comparison",
        "purpose": "Q8 quality comparison against existing Empero; no default promotion",
        "generated_root": str(WORK),
        "regeneration": str(Path(__file__).resolve()),
    }


def verify_metadata(item):
    url = f"https://huggingface.co/api/models/{item['repository']}/tree/{item['revision']}?recursive=true"
    with open_url(url) as response:
        rows = json.loads(response.read(2**20))
    match = next((row for row in rows if row.get("path") == item["file"]), None)
    if not match or (match.get("size"), match.get("lfs", {}).get("oid")) != (
        item["bytes"],
        item["sha256"],
    ):
        raise RuntimeError("Pinned publisher metadata differs; no download admitted")


def disk_guard(remaining):
    if shutil.disk_usage("C:\\").free < 15 * 2**30:
        raise RuntimeError("C: free-space guard")
    if shutil.disk_usage(ROOT).free < 15 * 2**30 + GENERATED_ESTIMATE:
        raise RuntimeError("D: generated-output free-space guard")
    if shutil.disk_usage(LIBRARY).free < 15 * 2**30 + remaining:
        raise RuntimeError("F: permanent-library free-space guard")


def plan():
    items = [identity(key) for key in MODELS]
    remaining = sum(item["bytes"] for item in items if not Path(item["path"]).exists())
    disk_guard(remaining)
    return {
        "models": items,
        "new_permanent_bytes_upper_bound": remaining,
        "generated_peak_bytes": GENERATED_ESTIMATE,
        "all_model_files_stay_under": str(LIBRARY),
        "originals_profiles_defaults_credentials_preserved": True,
        "models_loaded": False,
    }


def acquire(selection):
    item = identity(selection)
    target = Path(item["path"])
    part = target.with_suffix(".gguf.partial")
    receipt = WORK / (selection + "-acquisition.json")
    if not ROOT.is_dir() or not LIBRARY.is_dir():
        raise RuntimeError("Owned output/model roots unavailable")
    if not target.resolve().is_relative_to(LIBRARY.resolve()):
        raise RuntimeError("Model escaped owned library")
    for name in ("TEMP", "TMP", "TMPDIR"):
        if not Path(os.environ.get(name, "")).resolve().is_relative_to(ROOT.resolve()):
            raise RuntimeError("Temporary output outside D:")
    verify_metadata(item)
    if receipt.exists():
        prior = json.loads(receipt.read_text())
        if any(
            prior.get(key) != item[key]
            for key in (
                "repository",
                "revision",
                "file",
                "bytes",
                "sha256",
                "path",
                "owner",
            )
        ):
            raise RuntimeError("Acquisition ownership differs; preserved")
    elif target.exists() or part.exists():
        raise RuntimeError("Unowned existing asset/partial preserved")
    if target.exists():
        if target.stat().st_size != item["bytes"] or digest(target) != item["sha256"]:
            raise RuntimeError("Existing model differs; preserved")
        return {**item, "state": "verified", "reused": True}
    disk_guard(item["bytes"] - (part.stat().st_size if part.exists() else 0))
    WORK.mkdir(parents=True, exist_ok=True)
    try:
        item["state"] = "acquiring"
        receipt.write_text(json.dumps(item, indent=2) + "\n")
        target.parent.mkdir(parents=True, exist_ok=True)
        url = f"https://huggingface.co/{item['repository']}/resolve/{item['revision']}/{item['file']}?download=true"
        for attempt in range(6):
            offset = part.stat().st_size if part.exists() else 0
            if offset == item["bytes"]:
                break
            if offset > item["bytes"]:
                raise RuntimeError("Owned partial exceeds pinned size; preserved")
            disk_guard(item["bytes"] - offset)
            try:
                with open_url(
                    url, {"Range": f"bytes={offset}-{item['bytes'] - 1}"}
                ) as response:
                    content_range = response.headers.get("Content-Range", "")
                    expected = f"bytes {offset}-{item['bytes'] - 1}/{item['bytes']}"
                    if not (
                        (response.status == 206 and content_range == expected)
                        or (response.status == 200 and offset == 0)
                    ):
                        raise RuntimeError("Exact download range not confirmed")
                    with part.open("ab", buffering=0) as output:
                        reported = offset
                        while block := response.read(2**20):
                            if output.tell() + len(block) > item["bytes"]:
                                raise RuntimeError("Download exceeds pinned size")
                            output.write(block)
                            if output.tell() - reported >= 2**30:
                                reported = output.tell()
                                disk_guard(item["bytes"] - reported)
                                print(
                                    json.dumps(
                                        {
                                            "model": selection,
                                            "downloaded": reported,
                                            "total": item["bytes"],
                                        }
                                    ),
                                    flush=True,
                                )
                        os.fsync(output.fileno())
            except (OSError, TimeoutError, urllib.error.URLError) as error:
                print(
                    json.dumps(
                        {
                            "model": selection,
                            "attempt": attempt + 1,
                            "error": type(error).__name__,
                            "http_status": getattr(error, "code", None),
                        }
                    ),
                    flush=True,
                )
                if attempt == 5:
                    raise RuntimeError(
                        "Download unavailable; owned partial retained"
                    ) from None
                time.sleep(min(2**attempt, 15))
        if not part.exists() or part.stat().st_size != item["bytes"]:
            raise RuntimeError("Incomplete model; owned partial retained")
        print(
            json.dumps({"model": selection, "state": "verifying_full_sha256"}),
            flush=True,
        )
        if digest(part) != item["sha256"]:
            raise RuntimeError("Model checksum mismatch; unique failure preserved")
        with part.open("rb") as source:
            if source.read(4) != b"GGUF":
                raise RuntimeError("Verified artifact is not GGUF")
        part.rename(target)
        item.update(
            state="verified",
            verified_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            mtime_ns=target.stat().st_mtime_ns,
        )
        receipt.write_text(json.dumps(item, indent=2) + "\n")
        return item
    finally:
        # Weights are permanent assets, and partials/failure receipts are durable
        # acquisition evidence. No duplicate caches or disposable weight copies.
        pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "acquire"))
    parser.add_argument("--model", choices=(*MODELS, "all"), default="all")
    args = parser.parse_args()
    if args.action == "plan":
        print(json.dumps(plan(), indent=2))
        return
    plan()  # Admit the complete requested stage, not just its first artifact.
    for selection in MODELS if args.model == "all" else (args.model,):
        print(json.dumps(acquire(selection)), flush=True)


if __name__ == "__main__":
    main()
