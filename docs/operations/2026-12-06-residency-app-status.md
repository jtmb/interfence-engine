# Memory guards: adaptive residency status

The native app’s **Memory guards** page shows the shared controller’s load
record. The saved and effective weight-loading modes are shown separately, so
the profile’s saved choice is visible when a load uses a different mode. The
official engine runs separately; selecting it does not change the source of
these settings or status.

**Physical RAM adaptation** shows whether the controller reports a supported
adapter, whether it is enabled, and whether a working-set cap is active. The
working set is the backend process’s memory currently in physical RAM. The
page shows the reported free-RAM target, cap and latest verified adjustment.
An OS-default working set has no cap from the adapter. A reported unavailable
reason is shown directly; missing adapter data remains unknown. An unloaded
or stopped load displays **Inactive · last load only** and labels a retained cap
**Last observed working-set cap**. The RAM target is not a reservation. A
working-set cap can increase paging and latency; it does not reduce Windows
commit or move GPU weights.

When controller data expires or the app loses its connection, a retained
record is marked stale. Current RAM activity is unknown even if the retained
load state is `ready`. The cap is labeled last observed, and admission state
and GPU target are labeled last reported.

**Request admission** shows the controller’s structured state for new requests.
That decision can combine RAM, Windows commit, paging, and GPU memory signals.
The GPU headroom target is separately labeled and does not change the GPU
reserve used when loading a model. An explicitly GPU-specific state is shown
only when the controller supplies it separately. The app does not repeat the
combined feedback message, which can append a RAM adapter reason already
shown under **Physical RAM adaptation**.

## Verification

The focused windowless Rust UI test ran against the working checkout and
passed (exit 0, one test). It feeds the controller's existing
`allocation_policy.original_mode` field with `none` for a load in `ready`
state and verifies that the page displays saved `none` and effective `mmap`.
It also checks an offline `ready` record, the inactive past-load cap label,
an explicit unsupported reason appended to legacy combined feedback, and
missing RAM adapter status with generic request feedback still present.

```powershell
cargo test --locked --manifest-path scripts/runtime/interfence-engine/Cargo.toml ui::tests::residency_feedback_is_visible_without_implying_a_model_reload_or_hot_resize -- --exact
```

### Native capture, 2026-12-06

The disposable Rust fixture called the real app’s `App::render` from a
temporary copy of the app crate. It reused the windowless test’s app
construction and rendered with the native `egui_glow` painter and OpenGL 3.3
into a private framebuffer (a pixel buffer independent of the desktop).
A hidden Windows window supplied the graphics context and was verified
hidden before and after capture. The fixture delivered no user input, ran
no action handlers or runtime workers, and never called the controller or
official engine or wrote settings. No production code was changed for capture.
Only the temporary copy's sidebar endpoint text was replaced with
`fixture only`; the status text came from the final renderer and synthetic
controller data.

Both images are 1320 × 860. The synthetic settings document omits the
editable field list so the complete load-status section fits in the frame.

| Evidence file | What is visible | SHA-256 |
| --- | --- | --- |
| `artifacts/checks/residency-app-mapped-bounded.png` | Ready load; saved `none`, effective `mmap`, active adapter, 2147.484 MB target, 1342.177 MB cap and last adjustment, general request admission and separately labeled GPU target | `abdde3ab995c1c1a711830b3d89b602d13db8c974f788f6d739e2de9c7a9e91a` |
| `artifacts/checks/residency-app-unsupported.png` | Ready load; one explicit unsupported reason, inactive RAM adaptation, unknown cap, general request admission and separately labeled GPU target | `e7a33e725047f4ba2ab98db2e14e36530649042e1da8cd0bb1acb647d6ec7c35` |

`cargo test --offline --locked --manifest-path (Join-Path $scratch 'capture-crate/Cargo.toml') ui::capture_fixture::capture_memory_guards_offscreen -- --exact --nocapture`
exited 0 (one test passed). Here `$scratch` was the owned temporary copy.
The fixture verified the required text was inside the visible area and that
the old combined feedback did not repeat or misattribute the RAM adapter
reason. Both PNGs were decoded and visually inspected. The two test processes
exited normally, and the temporary crate, build output and dependency cache
were removed (754,188,570 bytes). Command output is in
`artifacts/checks/residency-app-review-checks-2026-12-06.log`.
