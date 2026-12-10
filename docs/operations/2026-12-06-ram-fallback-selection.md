# Choose copied or mapped weights at interactive load

The controller can choose between two verified load recipes for one public model
ID. A copied load uses private memory for the weights. A mapped load reads
weights through the model file and lets Windows manage which pages stay in RAM.
The source supports the choice; this change does not enable it in the installed
catalog or assign a cutoff.

## Catalog contract

Opt in on the existing guarded llama.cpp model's catalog entry with an
`interactive_load_fallback` object. Its fields are:

| Field | Requirement |
| --- | --- |
| `version` | Integer `1`. |
| `copied_profile_sha256` | Exact SHA-256 of the primary copied profile, also pinned by the entry's `profile_sha256`. |
| `mapped_profile` | JSON filename beside the primary profile; a different file in that same directory. |
| `mapped_profile_sha256` | Exact SHA-256 of the mapped profile, independently reviewed. |
| `copied`, `mapped` | Each contains `available_ram_bytes` and `commit_headroom_bytes`: positive integer byte cutoffs for that recipe, qualified separately. Mapped cutoffs cannot exceed copied cutoffs, and at least one must be lower. |

The controller reads and checks both profile hashes before using either. It
resolves both through the existing runtime plan and allocation adapter, checks
the executable hashes, and uses the existing native plan verifier to check any
wrapped bundle. Both must resolve under the selected public model ID with the
same guard, base executable, model bytes, verified head, and complete effective
launch arguments except for `--load-mode none` versus `mmap`. The exact profile
pins cover differences in the reviewed native bundle and allocation roles.
Unrelated differences in the effective plan fail the load.

## Where the choice happens

Only a queued interactive load reads memory. After plan checks, the controller
takes one fresh `K32GetPerformanceInfo` sample for available physical RAM and
system commit headroom (how much more memory Windows can promise to back). It
prefers copied if both copied cutoffs are met, otherwise mapped if both mapped
cutoffs are met. Unknown or stale counters, slow queries, corrupt recipes, or
insufficient capacity refuse the load. The selector does not touch the GPU or
start a process.

The one selected profile carries its exact RAM and commit cutoffs into guarded
startup. The guard queries the Windows counters again just before acquiring
backend ownership and immediately before resuming the suspended process.
Both checks require fresh readings and both selected cutoffs as well as the
saved admission floors. Existing stop floors still apply after launch.
The first sample is a routing input and never reserves memory. Any refusal
ends that load request; if a suspended child already exists, the guard retires
it without resuming it. Monitoring, model selection without loading,
benchmarks, and catalog entries without the opt-in retain their existing
behavior.

For copied profiles that explicitly support ready-only working-set control,
native health must succeed and the owned log must contain the complete loader
record `load_tensors: loading model tensors, this can take a while... (load_mode = none)`.
The guard rereads the log once at readiness to capture a record written during
the health poll. An unrelated `load_mode = none` message does not enable
control. Mapped read classification uses the existing checks.

## Evidence and limits

The installed `cf01631f…` copied and `d4f491e3…` mapped recipe pair resolved in an
offline plan probe under the same CyberTiel ID, model and integrated MTP head,
131072 context, and Q8 target and draft caches. Effective launch arguments
differed only in load mode. The mapped recipe uses a different verified bundle.

CPU fixtures run the actual queued selection and exercise both decisions,
profile and bundle tampering, unrelated argument changes, invalid capacity and
guard refusal. The canonical copied and wrapped mapped plans also pass through
guarded startup with Windows calls and runtime-file reads mocked: a fresh
reading below the chosen cutoff refuses before ownership. Separate guard
fixtures cover stale telemetry, retirement without resuming a suspended
child, and the exact readiness record. These tests do not establish a live
threshold. The single successful
copied load at 20.04 GiB free and the saved 200 MB guard floors cannot qualify
one. Before opting in, separately measure and review physical RAM and commit
cutoffs for both exact recipes, with the normal guard and workloads intact.

A second offline check paired the new copied-RAM profile with the actual
pinned mapped profile. Synthetic headroom selected `none` with the
ready-only working-set adapter, then `mmap` with the existing mapped
working-set adapter. Both plans retained the 131072 context and Q8 caches.
The check exited 0 and removed its temporary profile copies; see
`artifacts/checks/2026-12-06-cybertiel-fallback-combined-plan.log`. Its
synthetic cutoffs are not deployment recommendations.

The independent source recheck accepted the cutoff rechecks, the exact
loader confirmation, and the canonical-pair test on December 6. The six
fallback tests passed, with output in
`artifacts/checks/2026-12-06-fallback-final-focused.log`. The recheck did
not qualify either recipe's live cutoff or authorize a catalog change.
