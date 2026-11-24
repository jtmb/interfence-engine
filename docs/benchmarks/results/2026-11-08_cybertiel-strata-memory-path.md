# CyberTiel: Strata-inspired memory experiments

Date: 2026-11-08, America/Toronto. Scope: private host screening only.

**These experiments established no accepted speed improvement.** All stopped at
the first control, leaving positions2–4 unattempted. No complete answer, coding
verdict or matched decode aggregate exists for any row below. Original evidence
and installed profiles/catalog remain unchanged.

## Scoped owner-authorized RAM policy

After the CPU27 mapped5GiB stop, the owner explicitly authorized a lower physical
RAM floor. Separately declared4GiB and3GiB runs supersede the previous physical
5GiB early-stop/4GiB-hard-floor contract **only for those private benchmarks**.
They do not retain a hidden4GiB physical stop while advertising3GiB. The installed
interactive policy and benchmark default remain5GiB. Startup8GiB RAM/commit,
live5GiB commit,1GiB dedicated-GPU reserve, shared-growth/paging-write/native-error/
telemetry/ownership checks and180s inference bound remain unchanged. Each altered
manifest records the owner authorization and exact floor.

## Retained outcomes

All times below identify immutable private run directories on this date. RAM is
the minimum observed available physical memory, not model working set.

| Run time / candidate | Physical stop GiB | Load s | Min RAM GiB | Observed outcome |
| --- | ---: | ---: | ---: | --- |
| 050707 CPU27/t16-b16/allocated | 5 | — | 4.803 | RAM stop before readiness; previously reported |
| 051427 CPU27/t16-b12/mapped | 5 | 18.500 | 4.935 | RAM stop in prefill; previously reported |
| 052213 CPU27/mapped, authorized floor4 | 4 | 22.313 | 3.838 | RAM stop before a completed prompt chunk |
| 052448 CPU27/mapped, authorized floor3 | 3 | 19.782 | 2.749 | RAM stop before a completed prompt chunk |
| 053511 private MSVC CPU LRU4096/native thread pool | 3 | 73.688 | 6.762 | Inference timeout; no runtime eviction trace |
| 054311 private Clang/LLVM OpenMP CPU LRU4096 | 3 | 73.156 | 6.621 | Inference timeout; hook/operation trace, no eviction trace |
| 060008 native GPU expert cache10240MiB | 3 | — | 14.600 | Vulkan allocation2,966,814,720bytes failed |
| 060202 native GPU expert cache6144MiB | 3 | — | 15.211 | Process exited; native log: allocation2,175,664,128bytes failed |
| 060333 native GPU expert cache5120MiB | 3 | 4.281 | 2.965 | Cache allocated; prefill hit physical RAM stop |
| 061104 cache5120/stream16MiB/ubatch2048 | 3 | — | 14.511 | Shared-GPU hard stop before streaming activation |
| 061517 same, pageable CPU workspace | 3 | 21.843 | 9.328 | Streaming activated; inference timeout |

All owned backends and telemetry workers retired positively. Every started action
worker retired positively; no action worker existed for pre-readiness failures.
The6GiB cache run's primary process-lookup error is preserved alongside its native
allocation error rather than silently rewritten.

## What the source and fixtures actually establish

- Strata's bounded RAM/file tiers are applicable mechanisms, not proof that its
  distinct Qwen3.6 backend preserves this model's Q8 caches or resident budget.
- The private CPU LRU tracks completed mapped gate/up expert slices. Its fixture
  preserved2,097,152bytes through92 trims and rejected private heap memory. Neither
  real-model CPU build completed prefill or logged an eviction: higher available
  RAM alone is **not** a demonstrated cache benefit. Equal output sums in small
  CPU probes are diagnostics, not correctness or model speed acceptance.
- Pinned native `--moe-cache-mib` requires gate/up/down together on host. The plan
  uses `--n-cpu-moe 40`, retaining integrated MTP layer40 on GPU. The5GiB variant
  logged5,116.48MiB of cache for18,760MiB of host experts. Larger variants failed
  allocations; do not replay them unchanged.
- The loader-only streaming fixture preserved33,619,968bytes and destination
  offset across three16MiB-bounded uploads, each synchronized before source-page
  release. Original CPU, Vulkan and other runtime DLLs were retained; only
  `llama.dll` changed. No mapping, weight or numerical kernel was rewritten.
- The initial2048 plan logged576.36MiB of pinned `Vulkan_Host` CPU compute buffer
  and crossed shared-growth before inference. The pageable build logged the same
  size as `CPU` instead; peak shared use was275,087,360bytes and no resource guard
  fired. This is an observed workspace-allocation improvement, not a TPS win.
- At061517, the8538-token request reached only2048 prompt tokens: native progress
  reported61.92s /33.08tokens/s. No generated answer exists. Native large-batch
  cache policy deliberately bypasses its slot-map execution path, so prefill can
  reread almost all host experts. File-backed fitting alone did not achieve speed.

Current pageable streaming receipt SHA256:
`f5cce4b06aff7bdefb8c74cba6e3949639d5ed99b58ffac197368817467e876d`.
Failed candidates and their unique evidence are retained and not installed.

## Distinct follow-up

Use the earlier CPU26/t16-b12/allocated placement that produced three complete,
correct52–60TPS answers, but replace pinned CPU workspace with the tested pageable
path and increase target ubatch128→256. Both fresh arms use that treatment;
candidate-only ReBAR remains the matched variable. Batch512, exact V2 request,
sampler/thinking/output allowance, UD-Q4_K_XL, integrated MTP, Q8 target/draft and
context131072 stay fixed. Use the **default5GiB** physical policy, not the optional
lower floor. Actual CPU-workspace evidence is required; allocated expert sources
do not take the read-only-mapped expert release path. This is a distinct experiment,
not a replay of the failed fourth control or the failed disk-streaming candidate.

## Private evidence locations

Root: `D:\Codex\strata\benchmarks\2026-11-08\`. Full immutable IDs:

```text
2026-11-08_052213_140618_cybertiel-cpu27-t16-b12-min1024-mmap-rebar-abba-host-screen-ram4-owner-authorized
2026-11-08_052448_533469_cybertiel-cpu27-t16-b12-min1024-mmap-rebar-abba-host-screen-ram3-owner-authorized
2026-11-08_053511_639842_cybertiel-cpu27-t16-b12-min1024-mmap-rebar-abba-host-screen-ram3-owner-authorized-cache4096-native-cpu
2026-11-08_054311_644869_cybertiel-cpu27-t16-b12-min1024-mmap-rebar-abba-host-screen-ram3-owner-authorized-cache4096-clang-omp
2026-11-08_060008_283399_cybertiel-native-moe-cache10240-rebar-abba-host-screen-ram3-owner-authorized
2026-11-08_060202_145670_cybertiel-native-moe-cache6144-rebar-abba-host-screen-ram3-owner-authorized
2026-11-08_060333_430634_cybertiel-native-moe-cache5120-rebar-abba-host-screen-ram3-owner-authorized
2026-11-08_061104_632302_cybertiel-native-moe-cache5120-rebar-abba-host-screen-ram3-owner-authorized-stream16m-u2048
2026-11-08_061517_110217_cybertiel-native-moe-cache5120-rebar-abba-host-screen-ram3-owner-authorized-stream16m-u2048-pageable
```

Related: [earlier CPU27 stops](2026-11-08_cybertiel-cpu27-none-load-ram-stop.md),
[CPU26 partial matched result](2026-11-08_cybertiel-cpu26-t16-b12-shared-stop.md),
and the source research note (removed during the 2026-11-08 documentation cleanup).
