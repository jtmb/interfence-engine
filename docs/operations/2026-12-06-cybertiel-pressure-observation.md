# CyberTiel physical RAM: bounded observation and current limits

On 2026-12-06 the native physical-RAM pacing option passed a **CPU-only**
probe, but was not deployed. No new full-model pressure or recovery cycle was
exercised. Keep the option off pending a qualified native bundle and a safe
live load. No guard or production setting was changed.

## CPU fixture

Extracted `ggml_vk_admit_host_commit` verbatim from
`native/llama.cpp/ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp` into a temporary
header (SHA-256 `c6221c8faeced074e7a6811399f1104207cc292a4b30ca94eaf45b9c8058063d`).
Compiled `scripts/checks/host_resource_admission_probe.cpp` with MSVC against
that header and the native parser, substituting only the Windows telemetry
call and logging. The compiler and all 12 probe processes exited 0.
With pacing off, a low physical-RAM reading did not change the legacy commit
decision. Enabled pacing waited for physical recovery before admitting a
mock allocation, and refused on expiry. Both constraints, missing telemetry,
invalid settings, and overflow were covered. This exercised no Vulkan
allocation, GPU, production memory pressure, or model. Evidence:
`artifacts/checks/2026-12-06-native-ram-pacing-cpu.log`.

## One future observation, declared before any load

- **Authority and preconditions:** existing workloads stay running. Natural
  pressure only. Controlled pressure has no explicit owner approval; allocate
  **zero bytes of ballast**. Proceed only after a separately authorized load,
  the official Qwen4 stack has naturally retired, and the shared controller
  verifies an unloaded, empty queue, no other backend, and exact ownership.
  Pin the unchanged profile, installed bundle, executable, and saved guards
  before beginning. A pacing-on comparison also requires a qualified candidate,
  approval to stage it, and reviewed rollback.
- **Envelope:** one CyberTiel load via the existing controller, one private
  backend, no guard changes, a 15-minute observation and a 25-minute overall
  deadline. Keep the ordinary startup limit and request timeouts. At most one
  independently checked request before a bound, one during the observation,
  and one after refill. Leave all unrelated workloads alone. Do not retry a
  failed position unchanged.
- **Counters:** record time and exact backend PID and creation time, available
  physical RAM, system commit headroom, owned process working set and private
  commitment, page-in/page-out rates, adapter-wide dedicated/shared GPU
  readings, verified cap readback and refill, request result, and guard events.
  Do not treat GPU totals as model page movement or a cap value as measured
  resident bytes.
- **Stop and rollback:** stop this observation on timeout, missing ownership or
  telemetry, guard transition to stop, request failure, or unrelated work
  arriving. Retire only this observation's exact owned backend through the
  controller and verify it retired. An unexercised condition is not a pass.
  For any future activated candidate, restore only that transaction's pinned
  before-image at an approved idle boundary; never change the installed
  settings to create a pressure event.

## Today's entry check

The controller health response reported CyberTiel selected but `loaded: false`.
There was no private backend listener on 19082. The in-app browser's official
model-list response reported `qwen4-35b-a3b-compact` **loaded**. The CyberTiel
observation did not start: there was no safe memory-exclusive entry boundary.
This is not evidence that pressure did not occur, only that this cycle was
**not exercised**. The prior successful RAM adjustment record remains separate.
