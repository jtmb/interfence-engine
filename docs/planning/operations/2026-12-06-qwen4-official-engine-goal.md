# Plan record: Qwen4 official engine goal (2026-12-06)

Status: OPEN. Goal card `mxbrk36f-0-xljnqe` and its subtasks. This record takes
no acceptance result and closes no card.
Repository: interfence-engine
Planning directory: docs/planning/ (this file under docs/planning/operations/)

## Goal

Card `mxbrk36f-0-xljnqe`: the Qwen4 official-engine goal. Subtask cards named in
this record: `mxbfrpz1-6-7xn6p2` (physical-RAM pacing gate),
`mxbfry0w-12-tp8e6m` (cold-boundary shader), `mxbfry12-18-oyjyur` (host-RAM
matched comparison), `mxbh6c50-1y-zrep6z` (fast recipe).

## Decisions taken 2026-12-06

1. **Physical-RAM pacing gate: do not deploy.** It is qualified offline (17/17
   bounded CPU cases, three consecutive runs), but the live criterion "one
   declared live load under measured pressure" was not exercised, and no
   authority exists for a gate-enabled load under controlled pressure. It stays
   default-off; saved guards and the installed admission-only bundle are
   unchanged. Evidence: `docs/operations/2026-12-06-physical-ram-pacing-gate.md`.
2. **Cold-boundary shader stays open.** The source revision is identified
   (b11988, SDK 1.4.357.0) and the candidate rebuilt, but it is
   `UNQUALIFIED_NOT_INSTALLED`; installing unqualified native bytes needs owner
   authority at an idle boundary. The fix is recovered, so the "cannot be
   recovered" clause does not apply. Evidence:
   `docs/operations/2026-12-06-cybertiel-shader-provenance.md`.
3. **Fast-recipe title corrected.** The title now separates what is ACTIVE (the
   unmapped public recipe) from what is IMPLEMENTED-INACTIVE (automatic fallback
   and ready-only copied working-set control). No catalog entry declares them,
   and `interactive_load_fallback.py` is not among the deployed controller's 27
   modules. Evidence:
   `docs/operations/2026-12-06-fast-recipe-selected.md`.
4. **Admission-marker liveness fixed.** The idle preflight refused on file
   existence alone. It now reads the record and refuses only while the record is
   not positively retired or its recorded process still exists with the recorded
   creation time; malformed records still fail closed, and the preserved record
   was neither moved nor deleted. Evidence:
   `docs/memory/admission-marker-liveness.md`,
   `docs/operations/2026-12-06-cybertiel-host-ram-comparison.md`,
   `artifacts/checks/2026-12-06-host-ram-idle-preflight-after-fix.log`.

## Evidence locations

- Operations records: `docs/operations/2026-12-06-*.md`.
- Checks and raw logs: `artifacts/checks/2026-12-06-*.log`.
- Memory notes: `docs/memory/`.

## Unresolved owner-authority dependencies

- Authority to install and qualify the cold-boundary native candidate at an
  idle boundary.
- Authority for a gate-enabled live load under controlled pressure, or an
  approved pressure source.
- A qualified host-RAM candidate bundle (the profile's H: manifest is gone) and
  authority for a model load to run the matched comparison.
- Measured two-arm cutoffs and authority for a controller deployment to activate
  the fast-recipe fallback / working-set control.
