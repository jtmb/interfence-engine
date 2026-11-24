# CyberTiel CPU27 allocated and mapped loading: RAM guard stops

Date: 2026-11-08, America/Toronto.

The first control stopped during loading, before readiness or a request, at the
unchanged5GiB RAM early-stop floor. Available RAM fell from11.45GiB to4.80GiB in
13.562s. No action worker started; the owned backend and telemetry worker retired
cleanly, with no telemetry/retirement error. Positions2–4 were not attempted.
Installed profile/catalog hashes remained unchanged. There is no performance,
correctness, ReBAR or accepted-upgrade result. Do not replay this configuration.

CPU27 reduced the logged Vulkan model buffer from13,618.16MiB to13,330.16MiB,
exactly288MiB. The allocated CPU model buffer increased to8,355.31MiB. This
confirms the intended placement change, not sufficient RAM for eager loading or
a usable speed result. The raw stop witness is retained privately under:

`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_050707_727603_cybertiel-cpu27-t16-b16-min1024-none-rebar-abba-host-screen\`

## Distinct mapped follow-up: loaded, then stopped during prefill

The CPU27/t16-decode/t12-prefill mmap comparison was saved before inference under
`2026-11-08_051358_cpu27-t16-b12-mmap-rebar-predeclaration`. Its verification
receipt pins the exact model, MTP, context131072, Q8 caches, original guard
options, source/profile hashes and live ReBAR capability; no-spawn host preflight
passed. The focused35-test suite passed, including matched summary failure
retention and rejection of thread drift. Both arms use identical mmap argv;
only the candidate removes the process-local host-visible-memory disable.

The control became ready in18.5s and started the exact frozen V2 request, but the
unchanged5GiB RAM guard stopped prompt evaluation before a completed timing or
answer. Available RAM fell from12,550,402,048 bytes (11.69GiB) to5,298,827,264
bytes (4.935GiB). The abort sample retained19,707,834,368 bytes of commit headroom
and1,481,207,808 bytes of dedicated-GPU headroom; shared growth was101,535,744
bytes. The recorded stop was physical RAM, not a GPU reserve, timeout, native
error or telemetry failure. Backend, action worker and telemetry worker all
retired cleanly; installed profile/catalog hashes remained unchanged. No ReBAR
arm ran. No TPS/prefill gain or model upgrade is established.

Private raw evidence:

`D:\Codex\strata\benchmarks\2026-11-08\2026-11-08_051427_852608_cybertiel-cpu27-t16-b12-min1024-mmap-rebar-abba-host-screen\`

A read-only post-run inventory found11.98GiB available RAM and36.02GiB commit
headroom. The largest host process was vmmemWSL (7.224GiB working set); other
large residents included the owner's ChatGPT, browser and Discord processes.
Guest residents included OpenCode/MCP processes serving several repositories;
ownership and idleness sufficient to authorize evicting them were not established.
No unrelated workload was stopped, guest cache trimmed, system setting changed
or RAM guard lowered. Another blind thread variant is not justified: more host
capacity or a separately reviewed concrete residency reduction is needed. The
active goal remains open.
