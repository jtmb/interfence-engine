# Host-RAM GPU probe: offline loader fix (2026-12-06)

The original one-shot GPU receipt ended `failed_spent`: the default probe
retired with Windows status `0xC0000135` (DLL not found); the remaining three
positions never launched. Do not reuse or overwrite that receipt.

An offline `dumpbin /dependents` check found that `ggml-base.dll` imports
`libomp.dll`. The original verifier staged `ggml.dll` and `ggml-base.dll` beside
the executable, but left `libomp.dll` in a separate directory that was not on
the child search path. The verifier now uses the same staging function for
`--check-compile` and live execution. It places all three DLLs beside the probe
and checks their SHA-256 values against the candidate manifest before launch.

`python -B scripts/checks/verify_host_ram_candidate.py --check-compile` exited
0. The staged `libomp.dll` matched
`a12116ba72d1d6820407cf30be23da04ce79d6bb8a71a5ee71759c5a1faa6f1c`;
the other two pins also matched. The command did not run the probe or initialize
Vulkan, and removed its scratch. Evidence:
`artifacts/checks/2026-12-06-libomp-verifier-offline.log`.

The concurrent Host-RAM workstream then ran the corrected four-position
synthetic fixture. Its `…-retry-c9b3dc86edfa.jsonl` receipt finished
`passed_synthetic_only`: both transfers preserved 262,144 bytes, the RAM and
commit refusal cases refused as expected, and all four probes retired.

The verifier binds `--retry` to that existing one-shot filename and the exact
original failed receipt hash (`98e2f936…`). The source marks the execution
budget consumed, so both execution modes refuse before touching the artifact
root. The launch path also checks the gate under its runtime locks. Removing
either receipt cannot reopen the budget; offline compilation remains available.
Neither receipt is rewritten. No repeat was performed.

This is synthetic allocation evidence only, not model loading, live RAM
pacing, candidate cold-boundary qualification, or benchmark acceptance.
