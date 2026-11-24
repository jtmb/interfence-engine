# Strata allocation follow-up — 2026-11-02

Five further owned engine starts stopped before generation and positively retired.
Together with the prior nine starts, there is still no valid generated-TPS result.
All context, weight, KV, safety and installed-profile invariants remain intact.

| Time | Change | Stop | Peak shared MiB | Last allocation mark |
| --- | --- | --- | ---: | --- |
| 021306 | Optional dummy library warm-up off; allocation marks | shared GPU growth hard limit | 712.9 | strata trace: 1946 MiB free after before the prompt path init |
| 021628 | Four copy workers | shared GPU growth hard limit | 704.9 | strata trace: 1942 MiB free after before the prompt path init |
| 021750 | HIP memory logging; load-only | New native error | 122.3 | Before embedding placement completed |
| 022049 | PAL staged uploads below1GiB; load-only | shared GPU growth hard limit | 713.0 | strata trace: 1904 MiB free after before the prompt path init |
| 022651 | Upstream pageable fallback diagnostic; load-only | shared GPU growth hard limit | 715.7 | strata trace: 1956 MiB free after before the prompt path init |

HIP logging exposed `Video memory allocation failed` for a32MiB upload-pin resource
during the embedding copy. AMD PAL source identifies an optional on-the-fly host
pinning path with a staged-copy fallback. The supported per-process
GPU_PINNED_MIN_XFER_SIZE=1024 candidate avoided that allocation-failure message
and reached later prompt initialization under the unchanged guard. This is narrow
diagnostic evidence, not a qualified fix, speed result or proof of hardware failure.

The remaining stop persists with optional library warm-up off, four copy workers
and the upstream pageable staging fallback. That constrains the next diagnosis:
reducing those queues alone is insufficient. The last trace mark is immediately
before prompt-path initialization, with about1.9GiB reported free on the device.
HIP diagnostics also report missing gfx1100 rocSOLVER kpack objects. Their relevance
to the shared-memory growth is unproven; do not silently discard those warnings
or declare that this is VRAM spill, a driver defect, or failed model arithmetic.

Do not raise the128MiB sustained/256MiB hard shared-growth limits, reset the
pre-load baseline, disable native/error telemetry, or replay these configurations.
A supported allocation-level explanation/fix is required before further real
loads. A separate actual near128K run still requires23GiB host admission.

Source review:

- [HIP logging controls](https://rocmdocs.amd.com/projects/HIP/en/latest/how-to/logging.html).
- [PAL upload pinning and staged fallback](https://github.com/ROCm/clr/blob/develop/rocclr/device/pal/palblit.cpp).
- [PAL transfer thresholds and MiB units](https://github.com/ROCm/clr/blob/develop/rocclr/device/pal/palsettings.cpp).
- [Strata pinned source](https://github.com/Niko1221/Strata/tree/5e8a4cca7d690ac60ca37eb09e7d0e010099ad6d): optional warm-up, CPU-copy workers, pageable fallback and trace marks.
These sources describe the hypotheses; complete installed build provenance and
the exact remaining host allocation are not proven.

A preparation-only run hit Windows path length limits before creating any child.
The launcher now uses a short dated descriptive name plus a configuration hash,
retaining complete settings in its manifest. Four verified empty directories from
that failed preparation were removed; the separate receipt records their exact
paths and zero bytes. No machine-wide long-path setting was changed.

All five new scratch trees were removed: 4501 bytes, with exact paths in the
adjacent summary. Minimal unique allocation evidence remains in the existing D:
task root for review. No inference process or8082/19082/19083 listener remains.
The installed original profile stays untouched, and27B testing remains deferred.
