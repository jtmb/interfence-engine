"""Replace generated shader arrays with verified original DLL bytes, not new math.

Requires a complete, validated extraction and matching array-order anchors. Writes
only generated files in the explicitly named owned build. Never edits source,
an installed/selected runtime, or the original DLL.
"""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "runtime"))
from artifact_root import owned_root


def sha(data):
    return hashlib.sha256(data).hexdigest()


def replace_array(text, name, payload, expected):
    pattern = (
        r"const uint64_t " + re.escape(name) + r"_len = (\d+);\s*"
        r"const unsigned char " + re.escape(name) + r"_data\[(\d+)\] = \{([^}]*)\};"
    )
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise ValueError("One exact generated shader definition required: " + name)
    match = matches[0]
    body = match[3]
    if re.sub(r"0x[0-9a-fA-F]+|[,\s]", "", body):
        raise ValueError("Unexpected generated shader body")
    before = bytes(int(value, 16) for value in re.findall(r"0x([0-9a-fA-F]+)", body))
    if (
        len(before) != int(match[1])
        or len(before) != int(match[2])
        or sha(before) != expected
    ):
        raise ValueError(
            "Generated shader bytes differ from the validated extraction: " + name
        )
    lines = [
        "".join("0x" + format(v, "x") + "," for v in payload[at : at + 12])
        for at in range(0, len(payload), 12)
    ]
    replacement = (
        "const uint64_t "
        + name
        + "_len = "
        + str(len(payload))
        + ";\nconst unsigned char "
        + name
        + "_data["
        + str(len(payload))
        + "] = {\n"
        + "\n".join(lines)
        + "\n};"
    )
    return text[: match.start()] + replacement + text[match.end() :]


def preserve(audit_path, original_path, candidate_path, build):
    audit = json.loads(audit_path.read_text())
    original = original_path.read_bytes()
    if (
        sha(original) != audit["original_dll_sha256"]
        or sha(candidate_path.read_bytes()) != audit["candidate_dll_sha256"]
    ):
        raise ValueError("Audited DLL identity changed")
    if not audit["candidate_extraction_exactly_matches_all_compiled_shader_files"]:
        raise ValueError("Complete candidate extraction was not validated")
    old = audit["original"]
    new = audit["candidate"]
    if len(old) != len(new) or not 1 <= len(old) <= 10000:
        raise ValueError("Shader array count differs or exceeds the resource bound")
    exact = sum(a["sha256"] == b["sha256"] for a, b in zip(old, new))
    if exact * 4 < len(old) * 3:
        raise ValueError("Insufficient unchanged array-order anchors")
    mapping = {}
    for a, b in zip(old, new):
        payload = original[a["offset"] : a["offset"] + a["bytes"]]
        if sha(payload) != a["sha256"] or not payload.startswith(b"\x03\x02\x23\x07"):
            raise ValueError("Original shader extraction changed")
        if b["sha256"] in mapping and mapping[b["sha256"]] != payload:
            raise ValueError("Ambiguous original shader correspondence")
        mapping[b["sha256"]] = payload
    changes = {}
    paths = []
    for path in build.rglob("*.spv"):
        if not path.is_file():
            continue
        data = path.read_bytes()
        digest = sha(data)
        if digest not in mapping:
            raise ValueError("Compiled shader is outside the complete audited set")
        payload = mapping[digest]
        if payload != data:
            changes[path.stem] = {"path": path, "before": digest, "payload": payload}
            paths.append(path)
    if not changes:
        raise ValueError("No changed compiled shader bytes to preserve")
    generated = build / "ggml/src/ggml-vulkan"
    edits = []
    found = set()
    for path in generated.glob("*.comp.cpp"):
        text = path.read_bytes().decode("utf-8")
        after = text
        names = []
        for name, change in changes.items():
            if "const uint64_t " + name + "_len =" in after:
                after = replace_array(after, name, change["payload"], change["before"])
                found.add(name)
                names.append(name)
        if after != text:
            edits.append((path, text, after, names))
    if found != set(changes):
        raise ValueError("Generated shader symbol correspondence is incomplete")
    # Validate everything before changing any generated file.
    receipt = {
        "status": "generated_original_shaders_staged_not_linked",
        "unchanged_array_order_anchors": exact,
        "total_shader_arrays": len(old),
        "changed_shader_files": len(changes),
        "original_dll_sha256": sha(original),
        "prior_candidate_dll_sha256": audit["candidate_dll_sha256"],
        "correspondence": "Complete matching array count/order; unchanged anchors and unambiguous hash mapping. Final linked array-order verification still required.",
        "files": [],
        "shaders": [],
    }
    for path, before, after, names in edits:
        receipt["files"].append(
            {
                "path": str(path),
                "before_sha256": sha(before.encode()),
                "after_sha256": sha(after.encode()),
                "shaders": names,
            }
        )
        path.write_text(after, encoding="utf-8", newline="\n")
    for name, change in changes.items():
        change["path"].write_bytes(change["payload"])
        receipt["shaders"].append(
            {
                "name": name,
                "before_sha256": change["before"],
                "original_sha256": sha(change["payload"]),
                "original_bytes": len(change["payload"]),
            }
        )
    return receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--original", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    args = parser.parse_args()
    root = owned_root()
    if not args.build.resolve().is_relative_to(
        root
    ) or not args.receipt.resolve().is_relative_to(root):
        raise ValueError(
            "Generated edits and receipt must remain in the repository artifacts root"
        )
    if args.receipt.exists():
        raise ValueError("Previous preservation receipt remains immutable")
    receipt = preserve(args.audit, args.original, args.candidate, args.build)
    with args.receipt.open("x") as stream:
        json.dump(receipt, stream, indent=2)
    print(
        json.dumps(
            {k: v for k, v in receipt.items() if k not in ("files", "shaders")},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
