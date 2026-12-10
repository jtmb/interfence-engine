# Host-RAM comparison: dual guards in the owned load path

The bounded native load path can now opt into both policies for a position.
`GuardedQwen` accepts an explicit internal Host-RAM comparison option only
with a bounded CyberTiel benchmark, saved settings, and a verified native
plan. Other benchmark variants and interactive fallback are excluded.
The ordinary benchmark and interactive routes are unchanged.

`run_guard` creates the existing strict and saved policy pair for both the
foreground and telemetry worker. The first admission and the pre-resume
check apply both policies. Running checks also apply both, and any refusal
takes the existing owned retirement path. Reports preserve the policy names
that refused. Saved settings are passed as a snapshot; no settings file,
catalog, or installed runtime is written.

The mocked process tests exercise the actual bounded guard loop: either
policy prevents spawn at each of the four position slots, and either policy
can stop a running mock and retire it. No live model or GPU is needed.

The source controller rejects `host_ram_comparison` registrations in both
catalogs before selecting a backend. The internal routing component checks the
saved guard revision before creating the bounded session. The internal B/A/A/B driver uses the existing owned-controller
position runner; it revalidates the declaration before each position and
requires successful inference, clean exact retirement, both guard evidence and
unchanged protection before advancing. The position runner checks controller
support before load and verifies the effective dual-guard plan before sending
the request.

The comparison CLI remains declaration-only. No catalog entries or installed
modules were changed. This is not an authorization to run: a reviewed arm pair,
a reviewed change from the spent model position, and separate authorization at
verified idle remain prerequisites.

Independent review withheld live approval: bind the reviewed profile hash and
authorization to the controller's load decision, require the original engine
identity at generation without implicit reload, and bind the changed generation
condition and exact executed oracle before opening the route. The installed
descriptor and its selector-off counterpart were both refused by managed
profile validation; the comparison preflight still expects the historical
composite adapter. No validation gates were weakened.

Follow-up: the controller has offline-tested internal preconditions for an
exact position permit, a matching catalog/file pin, and the original still-loaded
process. The latter does not call selection or reload. These preconditions are
not exposed to HTTP while live support is disabled. The position runner verifies
the actual oracle path and hash before use; the bounded comparison plan appends
the common `--reasoning-budget 6144` without modifying the frozen request.
Applied token usage still needs observation in an authorized live run.

An offline reconstruction from the exact managed profile (rather than the
declaration's altered qualification and tradeoff metadata) produced two
in-memory profiles accepted by `runtime_plan`: canonical JSON SHA-256 A
`3c1c64cbf5a7df3d55e780996e3a4de76252cfd7cc5dc403db86316c805c454e`
and B `6507e969479948a8018d884540214a61c54994eab4b8ff5dc1c5ae679bfa1542`.
The comparison gate still refuses this adapter, so this is not an eligible
pair. The executable oracle matched `9fc3c5e0…`. Evidence:
`artifacts/checks/2026-12-06-host-ram-disabled-binding-pins.log`.
