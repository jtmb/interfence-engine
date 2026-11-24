# Strata Coder guarded startup screens — 2026-11-02

Strata was tested first under the newly active optimization goal. All nine attempts
stopped before generation, with exact private Job retirement confirmed. No generated
TPS, task-correctness result or accepted upgrade exists. The original profile and9B
profile hashes still match. No user workload, service, driver, BIOS or pagefile was changed.

Configured context stayed131072, KV stayedINT8, and the existing IQ1_M/Huihui/MTP
assets stayed unchanged. Available RAM was about18GiB, so the separate23GiB
admission for an actual near128K input was not met. These were short-input startup
screens under the current8GiB admission,5GiB early/4GiB hard RAM and commit floors,
1GiB dedicated GPU reserve, shared-memory/paging/error stops and owned retirement.

| Run time | Candidate | Stop | Peak shared / growth MiB | Replies |
| --- | --- | --- | ---: | ---: |
| 015222 | control | shared GPU growth hard limit | 721.8 / 585.2 | 0 |
| 015355 | control; PCIe 0.55 | shared GPU growth hard limit | 474.9 / 327.9 | 0 |
| 015410 | mmap; PCIe 0.55 | shared GPU growth hard limit | 474.9 / 327.9 | 0 |
| 015731 | control; PCIe 0.55; embedding VRAM | dedicated GPU headroom early-stop limit | 229.5 / 100.6 | 0 |
| 015910 | control; PCIe 0.55; embedding VRAM; cache 3500 | shared GPU growth hard limit | 840.5 / 718.1 | 0 |
| 020011 | control; PCIe 0.55; embedding VRAM; cache 3500; prefill 512 | shared GPU growth hard limit | 789.5 / 666.6 | 0 |
| 020116 | control; PCIe 0.55; embedding VRAM; cache 3500; prefill 128 | shared GPU growth hard limit | 789.1 / 663.9 | 0 |
| 020239 | control; PCIe 0.55; embedding VRAM; cache 3500; prefill 128; plain hipBLAS | shared GPU growth hard limit | 610.8 / 488.2 | 0 |
| 020444 | control; PCIe 0.55; embedding VRAM; cache 3500; prefill 512; staging ring 8 | shared GPU growth hard limit | 728.0 / 600.3 | 0 |

The initial automatic PCIe probe reported27.7GB/s and resolved its share to0.55.
An explicit0.55 skipped that probe but did not avoid the startup stop. Moving the
identical322MiB embedding into VRAM passed the first shared-memory stop, then
the original expert budget hit the dedicated reserve. Reducing the expert budget
to3500 passed that point but later startup allocations crossed the shared guard.
Smaller prompt chunks, plain hipBLAS and an8-slot SSD staging ring did not
suffice. These are rejected/incomplete candidates, not performance improvements.

The original budget path already logs mmap/file-tier mode: adding --mmap-experts
does not establish a distinct effective memory layout by itself. The requested4100
budget is measured in largest-blob units; the engine sizes5348 actual slots
(10.16GiB). The3500 budget sizes4557 actual slots (~8.7GiB). Smaller GPU caching
can increase CPU/SSD work. Smaller prefill chunks can worsen long-prompt latency;
the log warns that the3.5GiB RAM copy has no coverage of the lendable slots.

Windows shared-GPU counters alone do not identify spilled VRAM versus intentional
pinned host buffers. Upstream explains this distinction, but the precise remaining
local allocation was not established. The unchanged conservative guard therefore
stops; do not subtract assumed pinned bytes, reset its baseline after loading,
raise its limits, or call this a CPU fallback/crash diagnosis. Before any further
real load, review a supported allocation-specific proposal while retaining the
current safeguards. No new WHEA error was reported in these guarded samples.

Research sources:

- [User Reddit report](https://www.reddit.com/r/LocalLLaMA/comments/1xft2ae/have_8_gb_of_vram_and_32_gb_of_ram_you_can_run/): reports30–45 generatedt/s on Gyro S, NVIDIA/Linux/DDR5. Different weights, hardware, KV settings and actual occupancy prevent a direct acceptance comparison.
- [Windows pinned-host accounting](https://github.com/Niko1221/Strata/issues/141).
- [AMD configuration and precision tradeoffs](https://github.com/Niko1221/Strata/blob/main/docs/AMD_HIP.md).
- [Pinned source inspected](https://github.com/Niko1221/Strata/tree/5e8a4cca7d690ac60ca37eb09e7d0e010099ad6d): NativeEmbed placement, prefill staging-ring selection and supported hipBLASLt-table switch. This source inspection is not proof of the installed binary's complete build provenance.

The guard reader now also watches the separate engine log and includes the fatal
sample in reported extrema. It reuses the original host checks separately from
llama.cpp executable validation; policy thresholds and Job retirement are unchanged.
Existing43 no-load guard checks passed; the targeted fatal-extrema regression
passed after that fix; repository Python/PowerShell syntax checks passed.

Cleanup removed every new run's scratch tree, totaling10126bytes; exact paths and sizes
are in the adjacent summary. Prior policy-rejected paths were not retried. Minimal
failed-load evidence remains under the existing D: task root for the allocation
review. No model remains loaded. The overall goal stays open; further27B testing
is deferred until the Strata priority is resolved.
