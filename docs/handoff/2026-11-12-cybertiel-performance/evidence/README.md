# Evidence for the 2026-11-12 CyberTiel performance handoff

Copied from the host's benchmark roots so the reviewer needs no disk access.

- `manual/`: one `plan.json` plus the server `stderr.log` per manual run. The
  stderr files contain the authoritative `prompt eval time`, `eval time`,
  `draft acceptance` and buffer-size lines. The API key line is redacted.
- `ui/`: app benchmark `summary.json`/`telemetry.json` from the passing
  prompt-cache job and the failed speed/admission jobs.
- `historical/`: the accepted 2026-11-08 run's `result.json` (contains its argv)
  and the extracted timing lines.

Logs are stored as `.txt` because the repository ignores `*.log`. Nothing here
contains credentials, weights or binaries.
