"""Declare the CyberTiel host RAM comparison or rehearse its guards offline."""

import argparse
import hashlib
import json
import math
import os
from pathlib import Path, PureWindowsPath
import re

import current_condition_coding as coding
from cybertiel_domain_candidate import CANDIDATE_PROMPT_SHA256
import native_allocation_runtime as native


PROFILE_LIMIT = 256 * 1024
REFERENCE_LIMIT = 2 * 2**20
NATIVE_MEMBER_LIMIT = 128 * 2**20
POSITION_ORDER = "BAAB"
MAX_POSITION_SAMPLES = 66  # Admission, up to 64 running samples, and retirement.
# The checked-in CPU16 host-RAM control, excluding only the bundle pin and switch.
RECIPE_SHA256 = "1d9fdbb10ee8724e0d4dc888c769d83dbd4801a96bb47009159e3545c4fd02fb"
REQUEST_SHA256 = "983cc3d43ecb852d19505ce15665eeed98619df10dd1571661e4333d3eb5804b"
VERIFIER_SHA256 = "9fc3c5e04e2ae56328eda4fb2c2b392ec88ba8ef18098d55506602ef904eab27"


def _json_bytes(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _local_path(value):
    windows = PureWindowsPath(value)
    if windows.drive.casefold() == "h:" or windows.drive.startswith("\\"):
        raise ValueError(
            "Historical H: and network paths are unavailable to this offline preflight"
        )
    return Path(value)


def _read(path, limit):
    path = _local_path(path)
    resolved = _local_path(path.resolve(strict=True))
    if not resolved.is_file():
        raise ValueError(f"Preflight requires a regular file: {path}")
    with resolved.open("rb") as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError(f"Preflight input exceeds the {limit}-byte bound: {path}")
    return data


def _profile(source, pin):
    data = (
        _json_bytes(source)
        if isinstance(source, dict)
        else _read(source, PROFILE_LIMIT)
    )
    actual = _sha(data)
    if pin is not None and actual != pin:
        raise ValueError("Profile SHA-256 differs from its verified pin")
    return json.loads(data), actual


def _checked_profiles(control, candidate):
    for arm, profile, enabled in (("A", control, False), ("B", candidate, True)):
        descriptor = (
            profile.get("native_allocation") if isinstance(profile, dict) else None
        )
        if (
            not isinstance(descriptor, dict)
            or descriptor.get("adapter") != native.HOST_RAM_ADAPTER
            or descriptor.get("host_ram_admission") is not enabled
        ):
            raise ValueError(
                f"Arm {arm} requires host_ram_admission={str(enabled).lower()} on the host RAM adapter"
            )
        manifest = descriptor.get("manifest")
        if (
            isinstance(manifest, str)
            and PureWindowsPath(manifest).drive.casefold() == "h:"
        ):
            raise ValueError(
                "Historical H: host-RAM bundle is ineligible; a reviewed installed D: bundle is required"
            )

    unchanged = {
        **candidate,
        "native_allocation": {
            **candidate["native_allocation"],
            "host_ram_admission": False,
        },
    }
    if _json_bytes(control) != _json_bytes(unchanged):
        raise ValueError(
            "Profiles must differ only by native_allocation.host_ram_admission"
        )
    descriptor = control["native_allocation"]
    recipe = {
        **control,
        "native_allocation": {
            key: value
            for key, value in descriptor.items()
            if key not in ("host_ram_admission", "manifest", "manifest_sha256")
        },
    }
    if _sha(_json_bytes(recipe)) != RECIPE_SHA256:
        raise ValueError(
            "The common profile does not preserve the pinned CyberTiel recipe"
        )
    return descriptor


def _installed_manifest(descriptor, original_exe, original_sha256):
    root = native.OWNED_ROOT
    manifest = descriptor.get("manifest")
    pin = descriptor.get("manifest_sha256")
    if (
        not isinstance(manifest, str)
        or not isinstance(pin, str)
        or not re.fullmatch("[0-9a-f]{64}", pin)
    ):
        raise ValueError("An explicit installed manifest path and SHA-256 are required")

    def on_d(value):
        path = _local_path(value)
        if not path.is_absolute() or path.drive.casefold() != "d:":
            raise ValueError("Native allocation paths must stay on D:")
        resolved = _local_path(path.resolve())
        if resolved.drive.casefold() != "d:":
            raise ValueError("Native allocation paths must stay on D:")
        return resolved

    root = on_d(root)
    path = on_d(manifest)
    if not path.is_relative_to(root):
        raise ValueError(
            "Native allocation manifest is outside the owned D: allocation root"
        )
    data = _read(path, PROFILE_LIMIT)
    if _sha(data) != pin:
        raise ValueError("Native allocation build receipt changed")

    receipt = json.loads(data)
    # Reject off-drive dependencies before the runtime validator resolves or
    # reads anything named by the reviewed manifest.
    runtime = on_d(receipt["runtime_directory"])
    original = Path(original_exe)
    baseline = on_d(original.parent)
    executable = on_d(original)
    if runtime != path.parent / "runtime" or executable != baseline / original.name:
        raise ValueError(
            "Native allocation runtime or baseline is outside its build owner"
        )
    if _sha(_read(executable, NATIVE_MEMBER_LIMIT)) != original_sha256:
        raise ValueError("Original CyberTiel executable SHA-256 differs")
    members = receipt.get("files")
    if not isinstance(members, list) or not 1 <= len(members) <= 32:
        raise ValueError("Native bundle member bound exceeded")
    for row in members:
        name = row.get("name") if isinstance(row, dict) else None
        if not isinstance(name, str) or not name or PureWindowsPath(name).name != name:
            raise ValueError("Invalid native bundle member name")
        on_d(runtime / name)
        original_member = on_d(baseline / name)
        # The shared verifier bounds the candidate member; bound its original
        # comparison file before the verifier hashes it.
        if (
            not original_member.is_file()
            or original_member.stat().st_size > NATIVE_MEMBER_LIMIT
        ):
            raise ValueError(f"Missing or oversized original native member: {name}")
    original_projector = on_d(baseline / "mtmd.dll")
    if (
        not original_projector.is_file()
        or original_projector.stat().st_size > NATIVE_MEMBER_LIMIT
    ):
        raise ValueError("Missing or oversized original projector dependency")
    forwarding = receipt.get("cpu_projector_mapping", {}).get(
        "preserved_export_forwarders"
    )
    if forwarding is not None:
        on_d(forwarding["path"])
    native.verified_bundle(descriptor, original_exe)
    return {"manifest": str(path), "manifest_sha256": pin}


def _frozen_8k(reference_path):
    reference = json.loads(_read(reference_path, REFERENCE_LIMIT))
    try:
        requests = reference["requests"]
        index, body, prompt_tokens = coding.selected_requests(
            requests, False, fresh_8k=True
        )[0]
        prompt = body["messages"][0]["content"]
        raw_tokens = reference["raw_counts"][index - 1]
        pin = reference["request_sha256"][index - 1]
        first = {"requests": [body], "request_sha256": [pin]}
        if (
            type(raw_tokens) is not int
            or raw_tokens != 8348
            or pin != REQUEST_SHA256
            or _sha(prompt.encode()) != CANDIDATE_PROMPT_SHA256
            or not coding.frozen_reference_matches(
                [coding.request(body["model"], prompt)], first
            )
        ):
            raise ValueError(
                "Frozen 8K request body, SHA-256 or raw token count differs"
            )
    except (AttributeError, IndexError, KeyError, TypeError) as error:
        raise ValueError("Invalid frozen 8K reference format") from error
    return {
        "request_sha256": pin,
        "prompt_sha256": CANDIDATE_PROMPT_SHA256,
        "raw_prompt_tokens": raw_tokens,
        "templated_prompt_tokens": prompt_tokens,
        "model": body["model"],
        "maximum_output_tokens": body["max_tokens"],
    }


def declare(
    control,
    candidate,
    reference,
    verifier,
    *,
    control_sha256=None,
    candidate_sha256=None,
):
    """Accept already verified profile dictionaries or JSON paths; perform only offline reads."""
    control, control_pin = _profile(control, control_sha256)
    candidate, candidate_pin = _profile(candidate, candidate_sha256)
    descriptor = _checked_profiles(control, candidate)
    request = _frozen_8k(reference)
    if _sha(_read(verifier, PROFILE_LIMIT)) != VERIFIER_SHA256:
        raise ValueError("Independent interval verifier SHA-256 differs")
    bundle = _installed_manifest(descriptor, control["exe"], control["exe_sha256"])
    return {
        "state": "offline_declaration_only",
        "execution_authorized": False,
        "positions_executed": 0,
        "bundle": bundle,
        "frozen_request": request,
        "independent_verifier_sha256": VERIFIER_SHA256,
        "arms": {
            "A": {"host_ram_admission": False, "profile_sha256": control_pin},
            "B": {"host_ram_admission": True, "profile_sha256": candidate_pin},
        },
        "positions": [
            {
                "position": index,
                "arm": arm,
                "required_receipt": f"position-{index:02d}-{arm}.json",
            }
            for index, arm in enumerate(POSITION_ORDER, 1)
        ],
        "required_guards": [
            "Keep the saved interactive guards and the stricter benchmark guards enabled and unchanged in both arms.",
            "Retain native commit admission in both arms; only B adds native physical RAM admission.",
            "Use one owned controller/backend, with fresh engine ownership and clean retirement for each position.",
            "Stop on the first invalid position and retain distinct receipts for all scheduled positions.",
        ],
        "required_per_position": [
            "Exact native/client counts and frozen templated count with no prefix reuse.",
            "Natural stop with at least 512 output tokens and positive MTP activity and acceptance.",
            "Independent interval verifier pass and exact ordered context-key recall.",
            "Unchanged guard and protected file pins, verified retirement, load and first-token latency, "
            "prefill/decode rates and memory.",
        ],
    }


def _rehearse_position(trace, saved_policy, mapped_file_reads):
    from host_ram_comparison_policy import HostRamComparisonPolicy
    from qwen36_allocation_guard import GuardError

    if (
        not isinstance(trace, (list, tuple))
        or not 3 <= len(trace) <= MAX_POSITION_SAMPLES
    ):
        return {
            "state": "refused",
            "error": f"Each position needs 3 to {MAX_POSITION_SAMPLES} samples",
        }

    previous = -1
    for index, reading in enumerate(trace):
        if index == 0:
            phase = "admission"
        elif index == len(trace) - 1:
            phase = "retirement"
        else:
            phase = "running"
        try:
            if not isinstance(reading, (list, tuple)) or len(reading) != 2:
                raise ValueError("Expected a (clock, telemetry) pair")
            now, sample = reading
            if (
                type(now) not in (int, float)
                or not math.isfinite(now)
                or now < 0
                or now < previous
                or not isinstance(sample, dict)
            ):
                raise ValueError(
                    "Expected telemetry with a finite, nondecreasing clock"
                )
            if index == 0:
                policy = HostRamComparisonPolicy(sample, now, saved_policy=saved_policy)
            failures = policy.check(
                sample, now, admission=index == 0, mapped_file_reads=mapped_file_reads
            )
        except (GuardError, ValueError, OverflowError) as error:
            return {
                "state": "refused",
                "phase": phase,
                "sample": index + 1,
                "error": str(error),
            }
        if failures:
            return {
                "state": "refused",
                "phase": phase,
                "sample": index + 1,
                "guards": failures,
            }
        previous = now
    return {"state": "passed"}


def rehearse_guards(traces, *, saved_policy, mapped_file_reads=False):
    """Replay four synthetic traces in B/A/A/B order, without any file or host access.

    Each trace supplies (clock, telemetry) pairs: admission (also the fresh
    baseline), one or more running samples, then a retirement sample. Supply
    effective saved settings with Auto already resolved for the profile. The
    retirement sample checks guards only; it cannot establish real retirement.
    """
    if not isinstance(traces, (list, tuple)) or len(traces) != len(POSITION_ORDER):
        raise ValueError("Guard rehearsal needs four traces in B/A/A/B order")
    if type(mapped_file_reads) is not bool:
        raise ValueError("mapped_file_reads must be a boolean")
    refused = False
    positions = []
    for index, (arm, trace) in enumerate(zip(POSITION_ORDER, traces), 1):
        outcome = (
            {"state": "not_replayed"}
            if refused
            else _rehearse_position(trace, saved_policy, mapped_file_reads)
        )
        refused = refused or outcome["state"] == "refused"
        positions.append({"position": index, "arm": arm, **outcome})
    return {
        "state": "synthetic_guard_rehearsal",
        "execution_authorized": False,
        "positions_executed": 0,
        "bundle_qualified": False,
        "positions": positions,
    }


def drive_positions(run_position):
    """Run fresh positions in order; never advance without positive evidence."""
    results = []
    for index, arm in enumerate(POSITION_ORDER, 1):
        row = run_position(index, arm)
        results.append(row)
        if not (
            row.get("status") == "passed"
            and row.get("retired") is True
            and row.get("exact_engine_retired") is True
            and row.get("guard_settings_unchanged") is True
            and row.get("protected_files_unchanged") is True
            and (row.get("guard_outcome") or {}).get("status")
            == "bounded_inference_completed"
            and (row.get("guard_outcome") or {}).get("comparison_saved_policy")
            and not (row.get("guard_outcome") or {}).get("comparison_guard_refusals")
        ):
            break
    return results


def run_owned_comparison(
    control,
    candidate,
    reference,
    verifier,
    *,
    control_sha256,
    candidate_sha256,
    private_models,
    reference_model,
    guard_revision,
    output,
):
    """Internal driver for separately authorized use with the owned controller.

    Does not start a controller, write the catalog or offer a live CLI switch.
    """
    from artifact_root import require_owned

    executable_oracle = (
        Path(coding.__file__).with_name("verifiers") / "verify_intervals_v2.py"
    )
    if Path(verifier).resolve(strict=True) != executable_oracle.resolve(strict=True):
        raise ValueError("Comparison must pin the oracle the position runner executes")
    for pin in (control_sha256, candidate_sha256, guard_revision):
        if not isinstance(pin, str) or not re.fullmatch("[0-9a-f]{64}", pin):
            raise ValueError(
                "Comparison requires exact profile and guard revision hashes"
            )
    output = require_owned(output)
    if output.exists():
        raise ValueError("Comparison output already exists")
    if set(private_models) != {"A", "B"} or private_models["A"] == private_models["B"]:
        raise ValueError("Distinct private arm registrations required")
    inputs = (control, candidate, reference, verifier)
    pins = dict(control_sha256=control_sha256, candidate_sha256=candidate_sha256)
    declaration = declare(*inputs, **pins)
    if declaration["frozen_request"]["model"] != reference_model:
        raise ValueError("Frozen reference model differs")
    output.mkdir()

    def position(index, arm):
        if declare(*inputs, **pins) != declaration:
            raise RuntimeError("Comparison inputs changed before the next position")
        target = output / f"position-{index:02d}-{arm}"
        prior = os.environ.get("STRATA_BENCHMARK_DIR")
        try:
            coding.main(
                [
                    "--model",
                    private_models[arm],
                    "--private-model",
                    "--fresh-8k",
                    "--reference-model",
                    reference_model,
                    "--reference-inputs",
                    str(reference),
                    "--output",
                    str(target),
                    "--run",
                ],
                comparison_revision=guard_revision,
                comparison_profile_pin=declaration["arms"][arm]["profile_sha256"],
                comparison_oracle_pin=declaration["independent_verifier_sha256"],
            )
        except SystemExit as error:
            exit_code = error.code
        else:
            raise RuntimeError("Position did not report its exit status")
        finally:
            if prior is None:
                os.environ.pop("STRATA_BENCHMARK_DIR", None)
            else:
                os.environ["STRATA_BENCHMARK_DIR"] = prior
        row = json.loads(_read(target / "result.json", REFERENCE_LIMIT))
        if exit_code != 0:
            row = {**row, "status": "failed"}
        return row

    return drive_positions(position)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--control-profile", type=Path, required=True)
    parser.add_argument("--control-profile-sha256", required=True)
    parser.add_argument("--candidate-profile", type=Path, required=True)
    parser.add_argument("--candidate-profile-sha256", required=True)
    parser.add_argument("--reference-inputs", type=Path, required=True)
    parser.add_argument("--verifier", type=Path, required=True)
    args = parser.parse_args()
    try:
        declaration = declare(
            args.control_profile,
            args.candidate_profile,
            args.reference_inputs,
            args.verifier,
            control_sha256=args.control_profile_sha256,
            candidate_sha256=args.candidate_profile_sha256,
        )
    except (
        AttributeError,
        KeyError,
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
    ) as error:
        parser.exit(1, f"Preflight refused: {error}\n")
    print(json.dumps(declaration, indent=2))


if __name__ == "__main__":
    main()
