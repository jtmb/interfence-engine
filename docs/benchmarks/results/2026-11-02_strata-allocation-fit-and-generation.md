# Strata allocation fit and generation — 2026-11-02

The private candidate now loads and generates under the unchanged guards. No TPS
upgrade is accepted: all eight completed coding replies failed the independent
interval oracle. Buffered reads reached24.79/44.50/48.16 generatedt/s in one
three-repeat screen, but other buffered trials stopped on paging pressure.
Direct reads avoided that pressure at4.88–6.30 generatedt/s. The original installed
profile remains unchanged; no candidate was installed or made the default.

This continuation covers23 dated guarded admissions after the earlier
[startup](2026-11-02_strata-coder-guarded-startup.md) and
[follow-up](2026-11-02_strata-allocation-followup.md) reports. Twenty-one have an
owned child identity and positive whole-Job retirement. Two earlier admission
stops have no child identity or positive retirement witness; their cleanup
refusals remain protected. The adjacent
[summary](2026-11-02_strata-allocation-fit-and-generation.summary.json) records
every run, stop, regeneration command, measurement and cleanup path.

## Allocation findings

- The mapped embedding accounts for322MiB of pinned host memory. The supported
  `STRATA_EMBED_VRAM=1` candidate uses the same embedding bytes in VRAM, increasing
  VRAM use. This is placement, not requantization.
- Corrected HIP allocation logging exposed a511,180,800-byte adaptive exchange
  allocation:192 maximum-sized2,662,400-byte expert blobs. This is487.5MiB of
  pinned host staging, distinct from the pageable copied-expert budget. Async
  adaptation remains enabled; `--adapt-swaps 2` bounds this double buffer to
  10.15625MiB, at the cost of slower cache adaptation.
- The prior hexadecimal HIP mask was parsed as zero by ROCclr's decimal parser.
  The corrected diagnostic uses decimal197632 and captures allocation locations.
  Traced runs are allocation diagnostics, not throughput acceptance.
- `GPU_PINNED_MIN_XFER_SIZE=1024` selects PAL staging for transfers below1GiB and
  avoided the observed32MiB upload-pin error. `GPU_MAX_SUBALLOC_SIZE=0` avoided
  an additional64MiB PAL pool observed on first generation. These process-scoped
  candidates can increase allocation/copy overhead; no driver setting was changed.
- `STRATA_PLE_COMPACT=1` transfers original quantized rows for GPU dequantization.
  It does **not** eliminate the full-capacity host staging allocation. No memory
  saving is claimed from that host allocation.

Load/status/unload succeeded first in a fault-fallback diagnostic, then without
that fallback. The unfaulted030433 load-only run also remained loaded beyond the
0.5-second sustained-growth window. `STRATA_TEST_PAGEABLE` was never used for a
generation benchmark. Successful loading alone is not TPS qualification.

## Generation and tradeoffs

All configurations retain131072 capacity, INT8 KV, the original IQ1_M/Huihui
weights and actual MTP. Short input is146 tokens. The4K input is the existing
synthetic-registry recipe, counted at4,085 tokens with the model's tokenizer.
These inputs do not establish occupied128K performance.

| Toronto run time | Candidate | Raw generatedt/s, ordered | Correctness / lifecycle |
| --- | --- | --- | --- |
| 032935 | Direct file tier,1GiB copied experts |4.88 | Oracle fail; natural stop, unload and retirement |
| 033130 | Direct file tier,3.5GiB copied experts |5.36 | Oracle fail; natural stop, unload and retirement |
| 033325 | Buffered + mapped-page release,3.5GiB copied experts |26.62 | Oracle fail; natural stop, unload and retirement |
| 033444 | Buffered + mapped-page release,1GiB copied experts |24.79 /44.50 /48.16 |0/3 correct; all natural stops, unload and retirement |
| 033650 | Same buffered candidate,5 CPU workers |Unavailable | Paging stop; retired before complete reply |
| 034019 | Direct +3.5GiB RAM copy adapting to requests |5.63 | Oracle fail;321 RAM experts moved; retired |
| 034210 | Buffered + page release,4,085-token input |Unavailable | Paging stop during prefill; retired |
| 034437 | Buffered + page release,larger3500 GPU budget |Unavailable | Paging stop during generation; retired |
| 034950 | Direct + adaptive RAM,512-token prefill chunks,4,085-token input |6.30 | Oracle fail; ordered retrieval3/3, natural stop, retired |

The033444 replies each contained296 output tokens; later requests reused139 of146
prompt tokens. Their TTFTs were15.50/0.149/0.115s, and task times27.38/6.77/6.24s.
Minimum available RAM was6.05GiB and peak dedicated GPU use17.83GiB. Those raw
rates are **failed-code diagnostics**, not correct-code throughput or an accepted
comparison against the original control.

The034950 reply contained420 tokens. Prefill read4,085 tokens in61.6145s
(66.30t/s), TTFT was61.76s, decode66.7189s and complete-task time128.34s.
MTP accepted294/349 drafts. Minimum available RAM was13.32GiB; peak dedicated
GPU use17.59GiB. The code used inclusive endpoint arithmetic for a half-open
subtraction task. Correct retrieval does not rescue the failed coding result.

Direct reads keep more RAM available but repeatedly read experts from SSD.
The last run's decode timing attributes448ms of each517ms window to CPU-pool
job waits, with about154GB of file-tier expert bytes requested during decode.
Adaptive RAM reduced some file work but did not establish a useful speed gain.
Buffered file reads can be substantially faster after warming, but mapped-page
release is a working-set hint and did not make larger inputs reliably fit.

Native topology inspection confirmed two32MiB L3 domains on logical CPUs0–11
and12–23. Five workers plus the host stay in the first domain under the logged
default affinity. That trial stopped on paging pressure; it provides no valid
worker-count speed comparison.

## Rejected no-model working-set experiment

A private Job working-set ceiling was considered to bound mapped residency.
Windows refused `SetInformationJobObject` with WinError1314, required privilege
unavailable. No child/model was spawned for either no-load check. The optional
limit and runner flag were removed, restoring the exact prior guard source.
The small failure receipts and failed source snapshots remain private. No token,
privilege, security policy, global cache or unrelated process was changed, and
the denial was not retried through another API.

## Admission, preservation and cleanup

All trials retain8GiB host admission,5GiB early stop protecting4GiB physical and
commit floors,1GiB dedicated GPU headroom, the original shared-growth/paging/error
stops, startup/action timeouts and positive exact Job retirement. No new WHEA/
System error was recorded in their guard samples. This is not a crash-cause verdict.
The separate23GiB admission for near128K input remains unmet and was not waived.

No Strata profile promotion, route/default change, model download or9B change was
made. The original profile still hashes to
`fc6e84e8e6f8ac335a669d0ed88df61a202b3725a8f86564e4f79ca1e7206c24`.

The sole private root remains
`D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen`
on D: NTFS BC35429A. Completed-run scratch reconciliation removed15,115bytes;
the summary lists every exact removed path, including removed empty directories.
The two protected scratch paths are:

- `2026-11-02_024747_strata-coder-short-control-5feed1f1\scratch`
- `2026-11-02_025201_strata-coder-short-control-195746d1\scratch`

Both failed the original retirement-evidence cleanup check and are retained;
neither deletion was retried. Existing protected OpenCode fixtures and original
F: paths are untouched. Raw logs/results, minimal versioned runner sources and
small diagnosis receipts remain as the reproducible inputs and unique failure
witnesses for these results. No dependency tree or compiled build was created.
There is no claim of Windows disk recovery from Linux measurements.

Regenerate this derived summary with the installed D: Python:
`python.exe -B scripts/benchmarks/summarize_strata.py`.
Earlier raw results and their dates remain unchanged. No upgrade is qualified;
fresh matched controls, complete correctness, deeper-context memory qualification
and native integration remain required before promotion.

## Primary sources and comparison limits

- [Pinned expert-source implementation](https://github.com/Niko1221/Strata/blob/5e8a4cca7d690ac60ca37eb09e7d0e010099ad6d/src/core/expert_source.cpp)
  and [driver](https://github.com/Niko1221/Strata/blob/5e8a4cca7d690ac60ca37eb09e7d0e010099ad6d/src/program/generate.cpp): direct reads, exchange buffers and mapped-page release. Source inspection is not complete installed-binary provenance.
- [ROCm PAL allocator](https://github.com/ROCm/clr/blob/develop/rocclr/device/pal/palresource.cpp),
  [settings](https://github.com/ROCm/clr/blob/develop/rocclr/device/pal/palsettings.cpp)
  and [flag parser](https://github.com/ROCm/clr/blob/develop/rocclr/utils/flags.cpp).
- [Windows Job limits](https://learn.microsoft.com/en-us/windows/win32/api/winnt/ns-winnt-jobobject_basic_limit_information).
- [User's Reddit report](https://www.reddit.com/r/LocalLLaMA/comments/1xft2ae/have_8_gb_of_vram_and_32_gb_of_ram_you_can_run/):
  NVIDIA/Linux/DDR5, Gyro S, different KV and MTP disabled. It is useful tuning
  context, not matched acceptance for Windows/HIP/DDR4 Coder with INT8 KV and MTP.
