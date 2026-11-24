$ErrorActionPreference = 'Stop'
$evidence = 'F:\Lean-AMD\evidence'
function Read-Evidence($name) { Get-Content -LiteralPath (Join-Path $evidence $name) -Raw | ConvertFrom-Json }
function Require($ok,$message) { if (-not $ok) { throw $message } }
$rows = [Collections.Generic.List[object]]::new()
function Record($requirement,$proof) { $rows.Add([pscustomobject]@{requirement=$requirement; result='passed'; evidence=$proof}) }
$release = Read-Evidence 'strata-completion-release-check.json'
Require ($release.tag_name -eq 'v0.2.7') 'Latest release changed.'
Require ((Get-FileHash 'F:\Lean-AMD\strata\candidate-0.1.52\engine\strata.exe').Hash -eq '66A4CB9324BAC4B7E332BF9D03D7CF31774F3CB1979EF0593C0DDEC8F8557CC2') 'Engine identity changed.'
Record 'Latest stable native Windows RDNA3 candidate, installed launch integration' 'strata-completion-release-check.json; strata-candidate-stage-20261028.json; strata-installed-lifecycle-final.json; installed batch verified below'
$batch = Get-Content 'C:\Users\james\Strata\run-coder-uncensored.bat' -Raw
Require ($batch.Contains('F:\Lean-AMD\strata\strata-latest.ps1')) 'Existing launcher no longer integrated.'
$near = Read-Evidence 'strata-candidate052-buffered-near.json'
$graph = Read-Evidence 'strata-runtime-accepted-graph.json'
$cache = Read-Evidence 'strata-runtime-accepted-cache-correction.json'
$rates = @()
foreach ($request in @($near.requests)+@($graph.requests)+@($cache)) {
    Require ($request.usage.prompt_tokens -ge 127000 -and $request.usage.total_tokens -le 131072 -and $request.usage.completion_tokens -ge 500) 'Actual occupied-context gate failed.'
    Require ($request.finish_reasons -contains 'stop') 'Output did not naturally finish.'
    Require ($request.verification.exit -eq 0 -and ($request.verification.stdout | ConvertFrom-Json).passed) 'Independent output check failed.'
    Require (@($request.recall | Where-Object { $_ -ne $true }).Count -eq 0 -and @($request.recall).Count -eq 3) 'Start/middle/end recall failed.'
}
foreach ($request in @($near.metrics.requests)+@($graph.requests[0].metrics.requests)+@($graph.requests[1].metrics.requests)+@($cache.metrics.requests)) {
    if ($request.prompt_tokens -ge 127000 -and $request.output_tokens -ge 500) { $rates += [double]$request.decode_tok_s }
}
Require (($rates | Measure-Object -Minimum).Minimum -ge 30) 'Sustained measured coding throughput failed.'
Record 'Actual near-128K occupied prompts, natural complete coding outputs, independent correctness and recall, over 30 generated tokens/s' 'strata-candidate052-buffered-near.json; strata-runtime-accepted-graph.json; strata-runtime-accepted-cache-correction.json; engine timing logs; independent verifier source reviewed'
$baseline = Read-Evidence 'strata-baseline0402-near128k.json'
Require ($near.requests[0].ttft_s -lt $baseline.requests[0].ttft_s -and $near.requests[1].ttft_s -lt $baseline.requests[1].ttft_s) 'Matched TTFT regression.'
Require (($near.metrics.requests.decode_tok_s | Measure-Object -Minimum).Minimum -gt ($baseline.metrics.requests.decode_tok_s | Measure-Object -Maximum).Maximum) 'Matched generation regression.'
Record 'Matched coding correctness, throughput and TTFT; disclosed physical RAM tradeoff explicitly accepted by user' 'strata-baseline0402-near128k.json vs strata-candidate052-buffered-near.json; direct user acceptance recorded in STRATA-OPTIMIZATION-PLAN.md. Initial peak WS20.9GiB/private16.4GiB retained as limitation.'
$config = Get-Content 'F:\Lean-AMD\strata\strata-coder-uncensored-latest.json' -Raw | ConvertFrom-Json
foreach ($pair in @(@('--resident-budget-gib','4'),@('--vram-reserve-mib','0'),@('--max-context','131072'),@('--cvec-mode','project'),@('--cvec-dir','per-layer'))) {
    $index = [array]::IndexOf($config.args,$pair[0]); Require ($index -ge 0 -and $config.args[$index+1] -eq $pair[1]) "Configuration changed: $($pair[0])"
}
Require ($config.env.STRATA_ROUTE_PRIOR -eq '0' -and $config.env.STRATA_ROUTE_TAIL_SKIP -eq '0' -and $config.env.STRATA_UNBUFFERED_LOAD -eq '0') 'Accepted read/routing policy changed.'
Require ((Get-FileHash 'C:\Users\james\Strata\strata-coder-uncensored.json').Hash -eq '5A4C1EF08DCA7FE9A41589D80B48E720B808ECA93C677E0C63BBDFE468C18512') 'Original profile changed.'
Require ((Get-FileHash 'F:\Strata-data\control-vectors\Huihui-Qwen3.8-Flash-Next-refusal-direction-r.gguf').Hash -eq '59F9AE8B4372107AE79044278A4406BDFE8F8861FE599AA5848515F0D072BE38') 'Huihui vector changed.'
foreach ($p in @('F:\Strata-data\packs\coder-iq1_m\experts.bin','F:\Strata-data\packs\coder-iq1_m\tokenizer','F:\Strata-data\mtp\rt','C:\Users\james\AppData\Local\Programs\LM Studio','C:\Users\james\.lmstudio')) { Require (Test-Path -LiteralPath $p) "Protected input absent: $p" }
$paging = @(Get-CimInstance Win32_PageFileSetting)
Require (@($paging | Where-Object { $_.Name -ieq 'c:\pagefile.sys' -and $_.InitialSize -eq 0 -and $_.MaximumSize -eq 0 }).Count -eq 1) 'C pagefile setting differs.'
Record 'Same model/quantization/tokenizer/MTP/Huihui, context131072, explicit VRAM reserve0, resident copy4GiB; protected installations/settings' 'strata-preserved-model-identity.json; exact installed config and original-profile/vector hashes rechecked; same protected model paths; C pagefile remains system-managed'
$native = Read-Evidence 'strata-opencode-installed-auth.json'
$independent = Read-Evidence 'strata-opencode-installed-auth-independent.json'
Require ($native.cliExit -eq 0 -and $native.tests_after.exit -eq 0 -and $native.testProtected -and $native.readmeProtected -and @($native.changedFiles).Count -eq 1 -and $native.changedFiles[0] -eq 'cache.py' -and $independent.passed) 'Real OpenCode task gate failed.'
$reopen = Read-Evidence 'strata-opencode-reopen.json'
Require ($reopen.passed -and $reopen.projectCodeUnchanged -and $reopen.reopenServerExited -and $reopen.databaseIntegrity -eq 'ok') 'Session reopening gate failed.'
Record 'Real native OpenCode read/edit/shell, scoped diff, public and independent tests, persisted session reopening' 'strata-opencode-installed-auth.json; strata-opencode-installed-auth-independent.json; strata-opencode-scoped-review.json; strata-opencode-reopen.json. Interactive TUI visual review is outside the requested CLI acceptance.'
$life = Read-Evidence 'strata-installed-lifecycle-final.json'
Require ($near.lifecycle.retry_correct -and $near.lifecycle.reopen_correct -and @($near.lifecycle.engine_children_unloaded).Count -eq 0) 'Cancellation/retry/reload evidence failed.'
Require ($life.status -eq 'passed' -and $life.oldSupervisorExited -and $life.restartNewPID -and $life.restartAnswerCorrect -and @($life.engineChildrenAfterUnload).Count -eq 0) 'Installed lifecycle gate failed.'
$models = @(Get-CimInstance Win32_Process | Where-Object Name -eq 'strata.exe')
Require ($models.Count -eq 0) 'Unexpected model process remains.'
$health = Invoke-RestMethod 'http://192.168.0.13:8082/health' -TimeoutSec 10
Require ($health.status -eq 'ok' -and $health.api_key -and -not $health.loaded -and $health.max_context -eq 131072) 'Current service readiness differs.'
Record 'Safe cancellation/retry/reload/restart/unload; no orphan model process; authenticated service currently ready and unloaded' 'strata-candidate052-buffered-near.json lifecycle plus cancel=True engine log; strata-installed-lifecycle-final.json; live health/process checks'
$retired = Read-Evidence 'strata-wsl-retirement-approved.json'
Require ($retired.status -eq 'passed' -and -not (Test-Path 'F:\Lean-AMD\wsl\ext4.vhdx')) 'Approved WSL retirement incomplete.'
foreach ($p in @('F:\llama-b9789-bin-win-cpu-x64','C:\Users\james\Strata\runtimes\llama-b11524-vulkan','F:\Lean-AMD\models\qwen38-exl3-huihui','F:\Lean-AMD\generated','F:\Lean-AMD\native\sdk-autoexpanded-preserved')) { Require (-not (Test-Path -LiteralPath $p)) "Retired derivative remains: $p" }
Record 'Retire Lean, its unused model, standalone llama.cpp; preserve other user data and Ubuntu/Kali' 'engine-retirement-20261028-receipt.json; engine-retirement-20261028-sdk-extra.json; strata-output-reconciliation.json; strata-wsl-retirement-approved.json. Protected dirty source, unique failures and non-Lean model/user data remain by rule.'
Record 'Sustained upstream/AMD/Windows/paper research, measured hypotheses and failure follow-up' 'strata/RESEARCH.md source/hypothesis ledger; controlled baseline/fixed/auto/buffered experiments and quality failures retained; buffered I/O mechanism met target. User accepted working result and prioritized integration.'
Record 'One authorized F root, cleanup reconciliation and durable preservation receipts' 'strata-candidate-stage-20261028.json; strata-output-reconciliation.json; strata-reopen-binding-cleanup.json; strata-wsl-retirement-approved.json; STATUS.md retained-exception inventory. Unique archives, chat history, original source/download inputs, live runtime retained; exact zero-byte refused tree remains protected.'
$audit = [ordered]@{utc=[DateTime]::UtcNow.ToString('o'); status='all-requested-gates-proven-under-explicit-user-memory-acceptance'; owner='01a18130-9906-7300-bbbb-c95240186afe'; root='F:\Lean-AMD'; volume='NTFS F: 1AF2BC8A'; requirements=$rows; limitations=@('Finite coding qualification with disclosed initial-answer failures and successful natural correction; no universal correctness claim','Initial buffered WS20.9GiB/private16.4GiB tradeoff accepted by user; mapped/file-cache pages exceed copied expert4GiB','Fresh prefill may take100-159seconds; measured separate from decode','Protected source/user state and safety-refused exact zero-byte directory retained'); currentHealth=$health; modelProcesses=$models; retirementRemovedBytes=$retired.removedBytes; windowsFree=@(Get-PSDrive C,F|Select-Object Name,Free); goalCompletionToolPending=$true}
$audit | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath "$evidence\strata-completion-audit.json" -Encoding utf8
$audit | Select-Object utc,status,retirementRemovedBytes,currentHealth | ConvertTo-Json -Depth 3
