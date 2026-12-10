# Fast recipe selected - 2026-12-06

## What changed

The public CyberTiel catalog entry
`cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp` now points at the **unmapped** profile
`cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-v1.json`
(sha256 `cf01631f246b036192bc5be6af8817685d9ed783d40da3cbb5253c3f95b21ad3`,
identity `cpu16-u256-mtp3-t10-cache-v1`), instead of the adaptive mapped profile
`...-cache-adaptive-cold-mtp-v3.json`.

The parsed profile in that file equals the runtime's canonical
`managed_profile('cpu16-u256-mtp3-t10-cache-v1')` (JSON-dict equality, not byte
identity), so the guard accepts it and builds `--load-mode none`: weights are
copied into private memory at load instead of being faulted in from the model
file during every token.

The previous catalog is preserved at
`artifacts/benchmarks/2026-12-06_fast-recipe/evidence/models.json.bak-pre-fast-swap`.
Reverse by restoring it and restarting the controller (`strata-latest.ps1 -Action
Stop`, then `-Action Serve`). The adaptive profile file was not modified.

## Why

The mapped adaptive profile measured 43.0-48.2 tok/s decode across two runs and
logs millions of page faults during decode; the engine warns that CPU tensor
overrides with `mmap` cost performance. The same recipe copied into memory is the
historical 73.5 tok/s path. Loading it requires free RAM; it was not loadable
through the catalog before because the public entry pointed at the adaptive
profile.

## Evidence (probe, not benchmark acceptance)

- Free RAM at load: 20.04 GiB. Load wall **24.95 s**, model loaded at 131072
  context, correct merged-interval answer.
- 41-token reply: decode **60.726 tok/s**, prefill 279.9 tok/s on a 2,508-token
  prompt, draft 29/33 accepted, TTFT 8.99 s. Raw: `evidence/probe-41-token.json`.
- 1,082-token code reply (223-token prompt, thinking off): decode **57.14 tok/s**,
  prefill 89.09 tok/s, draft 761/960 accepted, TTFT 2.64 s, wall 21.58 s. The raw
  row for this one was printed but not persisted; the numbers are recorded here.
- OpenCode: `opencode run --model strata/cybertiel "Reply with exactly: fast recipe
  online"` answered `fast recipe online`; the model was left loaded.
- After load: engine private 26.81 GiB, RSS 10.09 GiB, host available 9.7 GiB.

So the fast recipe is real and fits at current RAM, but it does **not** reproduce
73.5: 57.1 tok/s on the longer reply is about 19 % above the mapped 48.1 and about
22 % below the 2026-11-13 figure. Two things differ from that figure: the AMD
driver was updated on 2026-11-17 (after 73.57 was measured) and the native bundle
is the admission-only adapter. The driver/power/MTP experiments are explicitly
closed in the records, so attribution stays on the open card and no driver change
was made.

## Limits

- Two short probes and one OpenCode reply; no independent oracle, no matched
  control, no pooled rate. This is not a benchmark acceptance and nothing was
  promoted.
- 57.1 was measured once. The historical 73.57 used a 412-token reply with thinking
  enabled; the workloads are not identical.
- Decode varies with content and draft acceptance; the 41-token reply's 60.7 is
  short-output-biased.

## Idle retention

The controller unloaded the model 300 s after the last request, so a check five
minutes later showed it unloaded. `models.json` now sets
`idle_timeout_seconds: 3600`, applied by a controller restart at the idle
boundary, and the model was reloaded and answered a short request (`ready`).
A request resets the timer; the catalog change is part of the same backed-up
edit as the profile switch.

## Source status later the same day (still not activated)

Automatic fallback and copied-page working-set control now exist in source. They
are **not activated**; nothing was loaded, restarted or benchmarked for them.

- **One-time fallback selection** (`scripts/runtime/interactive_load_fallback.py`,
  `select_load_config`). When a catalog entry declares `interactive_load_fallback`
  version 1, it verifies both exact profile pins (the copied pin must equal the
  entry's `profile_sha256`; the mapped pin is a distinct sibling filename), reads
  and hash-checks both profiles, proves they differ only in the reviewed load mode
  and loader metadata, takes one fresh host sample, and returns exactly one recipe
  with its declared RAM/commit cutoffs. It runs once in `RoutingBackend.load`,
  before `GuardedQwen` (and therefore before ownership or resume). The guard
  re-checks the same cutoffs with a fresh sample before ownership and again before
  resume (`check_recipe_headroom`), and a refusal ends the load: there is no retry
  with the other profile (`test_guard_refusal_does_not_attempt_mapped_recipe`).
- **Copied-page working-set control**
  (`windows-pageable-working-set-ready-only-v1`,
  `physical_residency.create_ready_physical_residency`). It attaches only after
  native health, an exact `load_tensors: ... (load_mode = none)` log record, a
  reviewed copied allocation record and an exact owner re-check. It never sets a
  startup cap (`ReadyCopiedWorkingSetControl.prepare_start` refuses; for the
  copied identity `create_physical_residency` and `startup_residency_window`
  return `None` before resume).

The public unmapped plan is **capable** of that ready-only control when a plan
declares it, but it remains **undeclared and therefore inactive by default**:
`managed_profile('cpu16-u256-mtp3-t10-cache-v1')` declares no
`allocation_capabilities` and no `copied_working_set_adapter`, while the same
identity built with the explicit `copied_working_set=True` declaration carries
the reviewed capability triple and the extra `copied_working_set_adapter` field.
`runtime_plan` accepts only that exact declared profile; any other declaration
is refused. The opt-in copied-ram profile
`cpu16-u256-mtp3-t10-cache-copied-ram-v1` already declares the same control.
`test_public_fast_identity_can_declare_ready_only_control_without_a_startup_cap`
proves both halves: the retained profile declares nothing, and the declared one
attaches only at ready (no pre-resume controller or settling window) while
`prepare_start` still refuses a startup cap.

The parsed-profile equality above is evidenced by this exact command (exit 0):

```text
python -B -c "import sys,json; sys.path.insert(0,'scripts/runtime'); import cybertiel_model as m; p=json.load(open('deploy/profiles/cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-v1.json',encoding='utf-8-sig')); print(p == m.managed_profile(m.MANAGED_FASTEST))"
```

Raw output:

```text
True
```

No-second-launch evidence, and which test proves what:
`test_guard_refusal_does_not_attempt_mapped_recipe` proves the routing layer
selects once and does not retry the other recipe after a mocked guard refusal;
`CanonicalLoadFallbackTests.test_copied_and_wrapped_mapped_startup_refuse_below_the_selected_cutoffs`
exercises the real guard on both canonical arms and asserts exactly one launch
with no owner created.

Why it is not active:

- The catalog entry has no `interactive_load_fallback` declaration, and no
  measured RAM/commit cutoffs exist for either arm, so there is nothing to fill
  in. `deploy/models.json` and the live `D:\Codex\strata\models.json` are
  identical (sha256 `380f89ac5f8798bf418534c4adcd0efb055e433201f20ee07effb8cdd28d6dcd`).
  The running controller (PID 9704, started 2026-12-06 09:25) loads the live
  runtime directory, which does not contain `interactive_load_fallback.py`;
  activation needs a deployment and a controller restart at an idle boundary.
- No catalog profile declares `copied_working_set_adapter`, so the public fast
  entry still relies on Windows paging. Activation needs a declared profile, a
  catalog entry, measured cutoffs and a deployment; none was made.

## Deployment snapshot pin

Raw `python -B scripts/runtime/snapshot_deployment.py --json` output (exit 0),
also preserved at `artifacts/checks/2026-12-06-snapshot-deployment.json`:

```json
{
  "live": "D:\\Codex\\strata",
  "deploy_files": 89,
  "engine": {
    "schema": 2,
    "patches": "scripts/runtime/patches/*.hpp",
    "trees": {
      "runtime": {
        "files": 3226,
        "bytes": 99676562,
        "tree_sha256": "9b7e3a9c401964295b4e0dfd576c3e8ecda76714606847cd7249eb23ebbd4efe",
        "path": "native/llama.cpp",
        "description": "Active CyberTiel expert-stream loader tree",
        "base_commit": "abb76ab380c7f3f731e365a859fb4cc64e939bb8",
        "note": "Vendored patched build tree. Excludes weights, binaries, builds and caches."
      },
      "workspace": {
        "files": 3284,
        "bytes": 100121009,
        "tree_sha256": "12a90bcd5d7709f91f72a54b86797c2f5542bfb602d8c93328e71339292404af",
        "path": "native/workspace",
        "description": "Native workspace/telemetry build tree",
        "base_commit": "abb76ab380c7f3f731e365a859fb4cc64e939bb8",
        "note": "Vendored patched build tree. Excludes weights, binaries, builds and caches."
      }
    }
  },
  "manifest": "C:\\Users\\james\\OneDrive\\Documents\\repos\\interfence-engine\\deploy\\manifest.json",
  "problems": [],
  "status": "match"
}
```

`deploy/models.json` is pinned in `deploy/manifest.json` at
`380f89ac5f8798bf418534c4adcd0efb055e433201f20ee07effb8cdd28d6dcd`, and
`deploy/runtime/controller-source.json` at
`b67439d3286da1448068231e00964cc84be1fc168870defcb759402fbda9f4c2`. The snapshot
was verified read-only (it pins the old controller); the new fallback modules are
not deployed there.

## Checks (source only, 2026-12-06)

- `python -B scripts/checks/check_repository.py`: exit 0, 300 Python files, no
  failures.
- `python -B -m unittest discover -s scripts/checks -p 'test_*.py'`: exit 0,
  695 run, 33 skipped, 0 failures, 0 errors.
- `python -B -m unittest discover -s scripts/checks -p test_allocation_adapters.py -v`:
  exit 0, 15 run, 0 failures, 0 errors.
- `python -B -m unittest discover -s scripts/checks -p test_interactive_load_fallback.py -v`:
  exit 0, 7 run, 0 failures, 0 errors.
Logs are under `artifacts/checks/2026-12-06-*.log`. This is CPU-only evidence:
no live load, no pressure response, no speed claim.
