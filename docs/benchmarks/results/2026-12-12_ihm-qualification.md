# IHM qualification: Qwen4-35B-A3B UD-IQ1_S at 131,072 context on the 16 GB host

## Predeclaration (committed before any qualification position ran)

### What is compared

| Item | Value |
|---|---|
| Candidate (B) | IHM native build `b13171-cuda12.4-sm75` (`e88a53c7...`): upstream `88405c1a`, native sm_75 SASS, `GGML_CUDA_FORCE_MMQ=ON`, opt-in lazy-release patch inactive. |
| Control (A) | Upstream llama.cpp `b13171` Windows CUDA 12.4 release (`eeb76673...`), sm_75 as PTX only. |
| Model | MOD-05: UD-IQ1_S, revision `3260a77d`. The primary shard is in the F: library; the PLE shard is on the D: SSD via `--shard`. |
| Profile | The canonical MOD-05 arguments from `nvidia_models.profile_document('MOD-05', cpu_threads=12, context_tokens=131072)`: `--ctx-size 131072 --parallel 1 --device CUDA0 -ngl 99 --threads 12 --threads-batch 12 --n-cpu-moe 28 --load-mode dio --no-host --fit off --flash-attn on --batch-size 512 --ubatch-size 128 --cache-type-k q4_0 --cache-type-v q4_0`. |
| Runner | [`ihm_abba.py`](../../../scripts/benchmarks/ihm_abba.py), which runs [`ihm_screen.py`](../../../scripts/benchmarks/ihm_screen.py) per position: isolated port 18082, 200 MiB RAM floor, saved commit stop, controller-backend stop, quiet-window admission at 6,500 MiB available. |
| Order | A, B, B, A. That is two fresh matched pairs, AB then BA, each position a fresh load. |
| Requests per position | 3 repeats of arithmetic (`391`), `is_prime` code, and a recall haystack of about 4.9K tokens with the needle at 70% depth. Temperature 0, top-k 1, seed 42, thinking on, reasoning budget 1536. |
| Environment | Identical for both arms. `CUDA_CACHE_MAXSIZE=4294967296` so the control's JIT results persist. `LLAMA_LAZY_RELEASE` unset. |
| Control warm-up | One control warm-up run with the same profile, excluded from the comparison, fills the driver JIT cache before position 1. Without it the control's first batched prefill JIT-compiles for minutes (screening `110228`). |

### Decision rule

- **Candidate qualifies at the 30 tok/s target (4.9K depth tier)** when all of
  these hold:
  - Every candidate answer is correct with a natural stop.
  - No candidate position is guard-stopped or refused.
  - Pooled decode (generated tokens over engine decode seconds) is at least
    30 tok/s in each candidate position.
- **Candidate is an accepted speed change over the control** only with at
  least 5% pooled and paired-geometric decode improvement across the complete
  matched set, with no stopped position in either arm.
- **Failures:** every position and every failure is reported. A guard-stopped
  position is not retried silently. Any retry is a new, reported attempt.

### Depth tiers reported separately

These are not part of this AB/BA. They come from screening, at 131,072
configured context (see the
[screening record](2026-12-12_ihm-phase2-qwen4-iq1s-screen.md)).

| Depth | Screening result |
|---|---|
| 19,304 tokens | 32.44 tok/s, correct (`115656`) |
| 31,938 tokens | 31.55 tok/s, correct (`121122`) |
| 64K and near 128K | Not demonstrated in screening: every attempt was stopped at the 200 MiB floor. **Superseded on 2026-12-12 by the shipped mapped-host profile:** 120,358 tokens at 33.13 tok/s standalone, and 121,037 tokens at 31.32 tok/s through OpenCode. See "About 120K filled context, owner requirement". |

### Controller integration evidence (separate from the AB/BA)

MOD-05 is loaded through the shared controller (8082, backend 19082) with the
catalog entry `qwen4-35b-a3b-ud-iq1s-ihm-128k`. It must answer correctly
through the controller and through OpenCode's `interfence-engine` provider,
then unload and retire.

## Amendment 1 (2026-12-12, committed before any qualification position ran)

Owner decisions on 2026-12-12 changed what ships, so the candidate changes
before the first position runs. The original predeclaration above stays as
written.

- **No quiet-window wait.** The owner rejected waiting for free RAM. Each
  position is admitted immediately with at least 2,048 MiB available, the saved
  physical-residency headroom target. The 200 MiB floor and the saved commit
  stop are unchanged. Available RAM at admission is reported for every
  position.
- **Candidate (B):** the shipped MOD-05 configuration. This is build
  `b13171-cuda12.4-sm75-maphost` (`llama-server.exe` `e88a53c7...`, `llama.dll`
  `7999b8a8...`) with the reviewed adapter `llamacpp-dio-mapped-host-v1`
  environment (`LLAMA_DIO_MAP_HOST=1`, `GGML_CUDA_REGISTER_HOST=0`). Host expert
  weights are file-mapped, and the saved-policy owned working-set control is
  attached (`--residency`).
- **Control (A):** the upstream `b13171` CUDA 12.4 release (`llama-server.exe`
  `8f3d4c00...`). It uses the identical environment, arguments and residency
  control. Upstream does not read `LLAMA_DIO_MAP_HOST`, so its host experts
  stay private copies.
- **Model files:** both shards are on the D: SSD at
  `D:\Interfence-data\models\unsloth-Qwen4-35B-A3B-GGUF-3260a77d\`, under the
  owner's exception. `--shard` is no longer needed because the shards are
  co-located.
- **Profile:** the canonical MOD-05 arguments now include `--no-op-offload`.
  Both arms run with it.
- **Decision rule unchanged.** It applies to "when RAM allows", as the owner
  defined it: qualification needs every candidate position at ≥30 tok/s,
  correct, and not stopped. A candidate position below 30 tok/s because RAM
  fell short of full residency does not qualify, and is reported with its
  available RAM.

## Results (2026-12-12, run under Amendment 1)

Raw per-position results are in `artifacts/ihm-phase2/<run_id>/result.json`.
The driver log is `artifacts/ihm-phase2/2026-12-12_qualification-abba.log`.

| Pos | Arm | Run | Admitted with | Load | Answers | Pooled decode | Lowest available | Outcome |
|---|---|---|---|---|---|---|---|---|
| warm-up | A | `185006` | 6,105 MiB | 29.3 s | 1 of 1 correct | 21.22 tok/s | 151 MiB | Excluded by design. Then stopped at the 200 MiB floor. |
| 1 | A | `185050` | 6,967 MiB | 25.5 s | 1 of 1 correct | 21.01 tok/s | 154 MiB | **Stopped** at the RAM floor at 47.4 s. Server private memory was 12,008 MiB. |
| 2 | B | `185142` | 2,376 MiB | 14.1 s | 9 of 9 correct, natural stop | **33.91 tok/s** | 1,915 MiB | Completed. |
| 3 | B | `185453` | 7,073 MiB | 9.6 s | 9 of 9 correct, natural stop | **35.55 tok/s** | 1,664 MiB | Completed. |
| 4 | A | `185800` | 6,774 MiB | 26.4 s | 1 of 1 correct | 17.72 tok/s | 47 MiB | **Stopped** at the RAM floor at 49.4 s. Server private memory was 12,006 MiB. |

### Per-request decode, candidate positions (tok/s)

Requests are labelled `a` (arithmetic), `c` (code) and `r` (recall), followed
by the repeat number.

| Pos | a0 | c0 | r0 | a1 | c1 | r1 | a2 | c2 | r2 |
|---|---|---|---|---|---|---|---|---|---|
| 2 | 13.9 | 28.7 | 36.7 | 39.3 | 37.2 | 37.7 | 38.9 | 38.7 | 37.3 |
| 3 | 37.5 | 37.5 | 37.1 | 36.7 | 35.1 | 33.5 | 34.0 | 33.5 | 35.8 |

- **Recall prefill (4,869 prompt tokens):** 125.0 / 136.6 / 136.4 tok/s in
  position 2, and 124.5 / 126.7 / 121.3 tok/s in position 3.
- **Position 2 started cold.** It was admitted with only 2.4 GiB available, while
  the previous control's memory was still being released, and its first request
  paged host experts in from the SSD (13.9 tok/s). The pooled figure includes
  that request.
- **Residency.** The owned working-set control made 20 adjustments in
  position 2 and 100 in position 3. It never needed the 1 GiB minimum: the
  effective caps were 4.17 GiB and 3.53 GiB.

### Protocol evidence per position (from each position's `result.json`)

**What TTFT means here.** Requests are non-streaming, so client-side
time-to-first-token was not measured. TTFT below is the engine's prompt
(prefill) time, `prompt_ms`, of the request.
- *Fresh TTFT* is the first request after load.
- *Warm TTFT* is the range over later short requests (arithmetic and code,
  38-51 prompt tokens).
- *Recall prompt time* covers 4,869 prompt tokens.

No request reused cached tokens (`cached_tokens` 0 everywhere).

| Pos | Load | Fresh TTFT | Warm TTFT | Recall prompt time | Output tokens per request | Raw decode seconds / tokens | VRAM before / loaded / after retirement | Retired |
|---|---|---|---|---|---|---|---|---|
| 1 A | 25.5 s | 4.11 s | n/a (stopped) | n/a | 51 | 2.43 s / 51 | 423 / 5,636 / 423 MiB | yes |
| 2 B | 14.1 s | 5.27 s (cold experts) | 0.53-2.15 s | 38.95 / 35.65 / 35.71 s | 54, 391, 153 each repeat | 52.91 s / 1,794 | 423 / 5,636 / 423 MiB | yes |
| 3 B | 9.6 s | 0.74 s | 0.64-0.85 s | 39.10 / 38.43 / 40.14 s | 54, 391, 153 each repeat | 50.46 s / 1,794 | 423 / 5,636 / 423 MiB | yes |
| 4 A | 26.4 s | 4.72 s | n/a (stopped) | n/a | 51 | 2.88 s / 51 | 423 / 5,636 / 423 MiB | yes |

- **GPU headroom.** The GTX 1660 Ti has 6,144 MiB of VRAM. With the model
  loaded, total use was 5,636 MiB, leaving about 500 MiB.
- **Retirement.** "Retired" means the runner stopped the server and VRAM
  returned to its pre-load value. The stopped control positions were retired
  the same way after the guard fired.
- **Copied experts.** Peak private memory is in the environment section below:
  the control holds the host experts as private copies, the candidate as file
  mappings.

### Deviations from protocol.md, stated explicitly

- **Correctness is a regex check on the final answer.**
  - Arithmetic must contain `391` as a standalone number.
  - The code answer must contain `def is_prime(n`. It is not executed, so this
    is not the protocol's "complete independent correctness pass".
  - Recall must reproduce the needle.
  - All candidate answers also have identical content hashes across repeats
    and positions (`content_sha256`).
- **Recall uses a single needle at 70% depth**, not the protocol's ordered
  retrieval of three context keys.
- **The AB/BA ran at 4.9K depth, not near-128K.** The context is configured
  at 131,072, but the matched comparison did not exercise the protocol's
  near-128K input. About 120K filled context was shown afterwards as single
  requests, not a matched AB/BA: 120,358 tokens standalone and 121,037 tokens
  through OpenCode. See "About 120K filled context, owner requirement". 64K
  was not measured separately.
- **Memory floor.**
  - The protocol's 23 GiB admission and 1 GiB sustained floor apply to the
    legacy near-128K CyberTiel profile on its larger host. This 16 GB host
    cannot satisfy them for any 35B model.
  - These positions ran with the IHM benchmark guards: a 200 MiB RAM floor, the
    saved commit stop, a watched controller backend port, and admission at
    2,048 MiB under Amendment 1.
  - The floor equals the saved interactive default. It is not stricter, as
    AGENTS.md asks benchmark guards to be. The Phase 2 subtask accepted this
    under the owner's 16 GB directive, and it is recorded here as a deviation.
- **Integration and lifecycle coverage is partial.**
  - Covered: OpenCode answering through the controller, plus unload and
    retirement.
  - Not exercised: scoped OpenCode file edits, cancellation, safe retry, and a
    saved-session reopen.

### How the arm-defining environment is evidenced

Both arms ran in one driver process. The parent shell set `LLAMA_DIO_MAP_HOST=1`,
`GGML_CUDA_REGISTER_HOST=0` and `CUDA_CACHE_MAXSIZE=4294967296` once, and every
position inherited them. The driver log `2026-12-12_qualification-abba.log` does
not contain these lines. What follows is the operator session's account of the
command that ran, not stored evidence:
`$env:CUDA_CACHE_MAXSIZE='4294967296'; $env:LLAMA_DIO_MAP_HOST='1';
$env:GGML_CUDA_REGISTER_HOST='0'; Remove-Item Env:LLAMA_LAZY_RELEASE`. `ihm_screen.py` recorded only
`LLAMA_LAZY_RELEASE` and `CUDA_CACHE_MAXSIZE` at the time, so the two mapped-host
variables do not appear in the run artifacts. The runner now records them
(Phases 3-6 review fix); the AB/BA was not rerun for this.

The evidence that the arms differed is indirect but specific:

- **Peak server private memory:** 12,008 / 12,006 MiB for the control positions
  against 7,541 / 7,541 MiB for the candidate positions. The 4.5 GiB gap is the
  host expert weights, about 4.65 GiB, held as private copies by the control and
  as file mappings by the candidate.
- **Buffer type:** screening run `172851` used the same build and environment
  with `-v`, and logged the host expert buffers as `CPU_Mapped` (2,848.00,
  1,848.00 and 272.81 MiB), beside `CUDA0` at 3,856.77 MiB. Run `173930` did not
  use `-v`, so it logs no buffer lines.
- **Same environment, different builds:** the upstream build does not contain
  the `LLAMA_DIO_MAP_HOST` code path, so it ignores the variable.

### Decision (predeclared rule)

- **Candidate qualifies at the 30 tok/s target (4.9K depth tier): yes.** Both
  candidate positions answered every request correctly with a natural stop.
  Neither was stopped, and pooled decode was 33.91 and 35.55 tok/s.
- **Candidate is an accepted speed change over the control: no, by rule.** Both
  control positions were stopped by the guard, and the rule requires no stopped
  position in either arm. The paired geometric ratio of 1.21 covers only the one
  matched request per pair that the control completed. It is reported, not used.
- **Why the control stops.** Upstream ignores `LLAMA_DIO_MAP_HOST`, so its host
  experts are private copies. Its private memory reaches about 12 GB, and the
  residency control cannot reclaim private pages fast enough (the same failure
  as screening run `172432`). The control cannot run under the saved guards on
  this host at all. The candidate's file-mapped host experts are exactly what
  makes the profile runnable.
- **When RAM is tight.** Dynamic residency keeps the model running, but slower:
  - 8.2 tok/s with 3.9 GiB available, through the controller
    (`180524_controller-mod05-check`).
  - 9.49 tok/s with about 5 GiB available and the primary shard on the SSD
    (`173930`).
  The owner judged the goal as "≥30 tok/s when RAM allows" (2026-12-12).

### Shipped configuration at depth, and through the controller (outside the AB/BA)

- **38.5K-token recall** (`185924_maphost-shipped-recall32k`). Same engine,
  mapped-host environment, arguments and residency control as candidate B.
  `CUDA_CACHE_MAXSIZE` was unset; the AB/BA set it to 4294967296. Admitted with
  7,094 MiB available, loaded in 12.2 s.
  - The cold first request (arithmetic, 54 tokens) decoded at 14.33 tok/s while
    host experts paged in.
  - The recall over 38,539 prompt tokens was correct, with a natural stop,
    prefill at 131.1 tok/s and decode at **35.28 tok/s**.
  - Pooled decode over both requests: 25.85 tok/s. The pool is dominated by the
    cold request, because the recall answer is only 153 tokens long.
  - No guard stop; lowest available RAM was 1,857 MiB; 15 residency adjustments.
- **Controller and OpenCode:** OpenCode CLI 2.4.6 with
  `-m interfence-engine/qwen4-35b-a3b-ud-iq1s-ihm-128k` ran session
  `ses_d93483700ffe63QXGZ5Qtrn3Co` and got back exactly `QWEN4-OPENCODE-OK`,
  finish `stop`, 107 s wall time including the cold load.
  - The controller reported `loaded=True` at 131,072 context, with allocation
    `llamacpp-dio-mapped-host-v1/mmap` and guard `ready`.
  - After `POST /v1/unload` it reported `loaded=False`, with nothing listening
    on 19082 and no `llama-server` process left.
  - The OpenCode JSON event stream is kept at
    `artifacts/ihm-phase2/2026-12-12_190511_opencode-provider-qwen4/opencode-run.jsonl`.
    The controller status lines were read live and are not stored.
  - That controller had been started at 18:05, before `4a9de73` (18:11) and
    `e45b471` were committed. The same applies to the earlier controller check
    `180524_controller-mod05-check`.
  - **Repeated on committed code.** The idle controller was restarted (PID
    42276) at commit `94502c8` and the OpenCode check repeated
    (`2026-12-12_191248_opencode-provider-qwen4-committed`: `opencode-run.jsonl`
    and `notes.txt`). Session `ses_d934143f2ffe4UqbDgz2g09Vf5` returned exactly
    `QWEN4-OPENCODE-OK`, finish `stop`, 118 s wall time including the cold load.
    - Status while loaded: `loaded=True`, 131,072 context,
      `llamacpp-dio-mapped-host-v1/mmap`, guard `ready`. The backend's private
      memory was 7,176 MiB, consistent with file-mapped host experts.
    - After unload: `loaded=False`, nothing listening on 19082, no
      `llama-server` process.

## Scope delivered against Phases 3-6 (2026-12-12)

The epic planned Phase 3 (custom expert scheduler), Phase 4 (PLE + sparse
attention), Phase 5 (speculation) and Phase 6 (qualification). The 30 tok/s
target qualified without the parts marked "not built".

| Phase | Delivered | Not built |
|---|---|---|
| 3. Expert scheduler | Static placement of the first 28 expert layers on the host (`--n-cpu-moe 28`), with host experts file-mapped and the owned working-set control adapting residency to free RAM (patch `llamacpp-b13171-dio-map-host`, adapter `llamacpp-dio-mapped-host-v1`). | No custom per-token expert scheduler, expert cache or prefetcher. Placement does not move between GPU and host at runtime. |
| 4. PLE + sparse attention | Lazy PLE from the Phase 2 patch (`llamacpp-b13171-lazy-release`, opt-in and inactive in the qualified profile), with both shards on the SSD. | No sparse attention. Attention is upstream flash attention with a q4_0 KV cache. |
| 5. Speculation | Nothing. | Not built. This UD-IQ1_S release carries no MTP head (no sidecar in the declaration), and no draft model was evaluated. |
| 6. Qualification | AB/BA above: the candidate qualifies at the 4.9K tier, and depth was shown to 38.5K. About 120K filled context was shown afterwards, standalone and through OpenCode (section below). | 64K was not measured separately. The about-120K results are single requests, not a matched AB/BA. |

## About 120K filled context, owner requirement (2026-12-12)

The owner restated the requirement as 30 tok/s with about 120K tokens of
context actually filled, measured on a real OpenCode request. The owner
required the agent to free RAM itself and prove the result. Both runs used the
shipped configuration: `b13171-cuda12.4-sm75-maphost`, adapter
`llamacpp-dio-mapped-host-v1`, the canonical MOD-05 arguments, and model files
on the D: SSD. Guards were unchanged: the 200 MiB floor, the saved commit stop,
and the saved residency policy.

**Freeing RAM.** Before each run the agent emptied the working sets of every
other process (`EmptyWorkingSet`). That closes nothing; pages fault back in on
use. The before and after figures printed during the session were not stored,
so they are not claimed here. The recorded values are:

- Standalone: 8,391 MiB available at admission (`result.json`).
- OpenCode run: 8,419 MiB available when OpenCode started (`notes.txt`), and
  8,289 MiB at the controller's baseline sample
  (`controller-guard-summary.json`).

**Standalone** (`200304_maphost-shipped-recall120k`):
- Admitted with 8,391 MiB available; loaded in 14.9 s.
- Recall over **120,358 prompt tokens**: correct, natural stop.
- Prefill 928.3 s (129.7 tok/s); decode **33.13 tok/s** (108 tokens).
- No guard stop. Lowest available RAM 2,197 MiB, peak private 7,149 MiB.
- VRAM 500, then 5,713, then 500 MiB after retirement.

**Through OpenCode** (`2026-12-12_202000_opencode-qwen4-120k`). OpenCode CLI
2.4.6 attached a 3,051-line log (needle at 70% depth) to a message for
`interfence-engine/qwen4-35b-a3b-ud-iq1s-ihm-128k`, through the controller
(8082) to the backend (19082). The controller engine log lines are copied to
`engine-timings.txt`.
- Main request (task 347): **121,037 prompt tokens** in 973.6 s (124.3 tok/s);
  decode **31.32 tok/s** (156 tokens).
- Thinking stayed on. OpenCode reports `reasoning: 0`, yet it counted 156
  output tokens for a 10-character answer, so the reasoning was produced but
  the provider did not report it separately. The standalone run, with the same
  profile, records 314 reasoning characters for its recall answer.
- The OpenCode answer was exactly `ZX-4471-QK`, finish `stop`, input 121,037
  tokens (session `ses_d9303b909ffeJgCXUc1oX0lINB`, `opencode-run.jsonl`).
- **A second, earlier request** (task 0) had 110,612 prompt tokens, about
  10.4K fewer than the main request. It took 845.0 s of prefill and decoded at
  34.47 tok/s.
  - Likely cause, not separately tested: OpenCode's title-generation call
    sends the attached file to the same model without the agent system
    prompt.
  - The main request waited behind it at the controller's busy gate (one 503,
    then an OpenCode retry). The whole OpenCode run took 30.7 minutes.
- Guard and RAM state from the controller's own session record, summarised in
  `controller-guard-summary.json`:
  - Status `bounded_inference_completed`; retired.
  - RAM and commit early stops are both 200,000,000 B, the saved interactive
    values, unchanged.
  - Lowest available RAM 1,946 MiB; lowest commit headroom 10,180 MiB.
  - Peak GPU dedicated 5,814 MiB and shared 970 MiB.
- The exact `opencode run` command, with provider and model, is in
  `notes.txt`.

**Enabling fixes:**
- The controller's backend read timeout is now a catalog setting (`f4e2b8f`;
  the default stays 600 s), set to 3,600 s in the catalog.
- The OpenCode provider `headerTimeout` is set to 3,600,000 ms. The default 5
  minutes and 3 retries would otherwise abort a 15-minute prefill.
- Both config files were backed up before editing.

**Not covered:**
- These are single requests, not a matched AB/BA.
- Correctness is the single-needle regex check.
- The doubled prefill from the second request is an OpenCode configuration
  matter. Giving title generation a small model would remove it, which is the
  owner's choice.
