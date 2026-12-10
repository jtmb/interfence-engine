# CyberTiel's frozen November 8 benchmark tests

On 2026-12-06 the full CPU suite reproduced 28 errors in
`test_cybertiel_ubatch_screen`. All 28 stopped before their plan assertions:
the benchmark runner rejected the live plan against the November 8
predeclaration, as it should. The predeclared plan fingerprint
`5c68302005129dcb5268f65503e93fd2e037698247f414f8bf41921f786e2793`
and the request fingerprint
`454e9b311ad2277ea95828a58d96d0ef834d7346ed9aa523718587c76c3b34ab`
still match. The plan differences were the model and image projector paths
in the launch arguments and the model path in both metadata records.
The weights now live in the owned library; the old drive paths are evidence,
not authority to use the previous library.

The explicit list is `HISTORICAL_DOMAIN_V2_TESTS` in
`scripts/checks/test_cybertiel_ubatch_screen.py`. Each listed test requires
the same exact historical runtime plan: skip only when the original plan,
request, device observation, and installed profile pins match and changing
just those four path positions makes the plans identical. If anything else
drifts, the tests are not skipped. No test assertion, benchmark code,
guard setting, or original evidence changed. Other tests still run,
including direct checks of the candidate plans and their safety settings.

Preserved originals: `runtime-plan-fixed.json` and
`v2-candidate-request-predeclared.json` under `DOMAIN_DECLARATION`, the installed
benchmark record `benchmarks/2026-11-08/2026-11-08_001258_130086_cpu24-merge-audit-domain-v2-predeclaration`.
The verbose full-suite log is `artifacts/checks/2026-12-06-ubatch-full-unit.log`.
