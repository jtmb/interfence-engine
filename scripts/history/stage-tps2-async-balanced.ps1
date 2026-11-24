$ErrorActionPreference='Stop'
$root='F:\Lean-AMD\strata'
$evidence='F:\Lean-AMD\evidence'
$path=Join-Path $root 'strata-coder-uncensored-latest.json'
$pending=Join-Path $root 'strata-coder-uncensored.async-balanced-pending.json'
$receipt=Join-Path $evidence 'strata-tps2-async-balanced-stage.json'
if((Test-Path -LiteralPath $receipt) -or (Test-Path -LiteralPath $pending)) {throw 'Existing staging evidence/source must be reconciled; no replay'}
$comparison=Get-Content -LiteralPath "$evidence\strata-tps2-async-balanced-six-vs-control.json" -Raw|ConvertFrom-Json
if($comparison.verified_requests_each -ne 6 -or $comparison.candidate_faster_positions -ne 6 -or $comparison.paired_geometric_rate_ratio -lt 1.05 -or $comparison.memory_gib.candidate.private -gt ($comparison.memory_gib.control.private+0.05)) {throw 'Controlled speed/memory admission failed'}
$cache=Get-Content -LiteralPath "$evidence\strata-tps2-async-balanced-cache.json" -Raw|ConvertFrom-Json
if($cache.status -ne 'completed-measurement' -or $cache.requests.Count -ne 3 -or -not $cache.server_stopped -or $cache.children_after_unload.Count -ne 0) {throw 'Broad candidate run not complete/retired'}
foreach($req in $cache.requests) {
 if(-not $req.ordered_retrieval_correct -or -not $req.occupied_context_valid -or 'stop' -notin $req.finish_reasons) {throw 'Near-context cache context/completion gate failed'}
}
if($cache.opencode.exit -ne 0 -or -not $cache.lifecycle.retry_correct -or -not $cache.lifecycle.reopen_correct -or $cache.lifecycle.health_unloaded.loaded -or $cache.lifecycle.engine_children_unloaded.Count) {throw 'Native/lifecycle gate failed'}
$review=Get-Content -LiteralPath "$evidence\strata-tps2-async-balanced-native-review.json" -Raw|ConvertFrom-Json
if(-not $review.independentPassed -or -not $review.manualDiffApproved -or -not $review.reopenPassed -or -not $review.matchedCacheNonRegression -or -not $review.frozenRepairVerified) {throw 'Matched quality, frozen repair or independent native review/reopen missing'}
$original=Get-Content -LiteralPath "$evidence\strata-tps2-original-config.json" -Raw|ConvertFrom-Json
if((Get-FileHash -LiteralPath $path).Hash -ne $original.sha256 -or (Get-FileHash -LiteralPath $original.backup).Hash -ne $original.sha256) {throw 'Original/working profile changed; preserve it'}
if((Get-FileHash -LiteralPath "$root\candidate-0.1.52\engine\strata.exe").Hash -ne $comparison.engineSHA256) {throw 'Qualified engine changed'}
if(Get-CimInstance Win32_Process -Filter "Name='strata.exe'") {throw 'An active model must be preserved'}
if((Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='F:'").VolumeSerialNumber -ne '1AF2BC8A') {throw 'Owned physical volume mismatch'}
$free=@(Get-PSDrive C,F)
if(($free|Where-Object Name -eq 'C').Free -lt 15GB -or ($free|Where-Object Name -eq 'F').Free -lt (15GB+100MB)) {throw 'Startup disk floor failed'}
foreach($dir in @('F:\Lean-AMD',$root)) {if((Get-Item -LiteralPath $dir).Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Owned source ancestor is a reparse point'}}
$r=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');status='staging';source=$path;recovery=$original.backup;beforeSHA256=$original.sha256;beforeFree=@($free|Select-Object Name,Free);qualification='strata-tps2-async-balanced-six-vs-control.json; strata-tps2-async-balanced-cache.json; strata-tps2-async-balanced-native-review.json'}
try {
 & "$root\strata-latest.ps1" -Action Stop
 if(Get-NetTCPConnection -LocalPort 8082 -State Listen -ErrorAction SilentlyContinue) {throw 'Existing HTTP supervisor not retired'}
 $cfg=Get-Content -LiteralPath $path -Raw|ConvertFrom-Json
 $cfg.args[[array]::IndexOf($cfg.args,'--resident-budget-gib')+1]='3.5'
 if($cfg.args -contains '--adapt-async') {throw 'Unexpected async override in original profile'}
 $cfg.args+=@('--adapt-async','1')
 $cfg.env|Add-Member -NotePropertyName STRATA_SH_STREAM -NotePropertyValue '0' -Force
 foreach($flag in @('--max-context','--vram-reserve-mib','--prefill','--kv','--expert-cache')) {
  $expected=@{'--max-context'='131072';'--vram-reserve-mib'='0';'--prefill'='auto';'--kv'='int8';'--expert-cache'='4100'}[$flag]
  if($cfg.args[[array]::IndexOf($cfg.args,$flag)+1] -ne $expected) {throw "Protected setting changed: $flag"}
 }
 $cfg|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $pending -Encoding utf8
 foreach($target in @($path,$pending)) {if((Resolve-Path -LiteralPath $target).ProviderPath -cne $target -or -not $target.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase) -or ((Get-Item -LiteralPath $target).Attributes -band [IO.FileAttributes]::ReparsePoint)) {throw 'Profile replacement containment failed'}}
 if((Get-FileHash -LiteralPath $path).Hash -ne $original.sha256) {throw 'Concurrent profile edit preserved'}
 [IO.File]::Move($pending,$path,$true)
 $r.afterSHA256=(Get-FileHash -LiteralPath $path).Hash
 $r.changed=@('--resident-budget-gib4 to3.5 to balance actual async memory','--adapt-async1','STRATA_SH_STREAM=0 explicitly (default was off)')
 & "$root\strata-latest.ps1" -Action Start
 $r.modelProcesses=@(Get-CimInstance Win32_Process -Filter "Name='strata.exe'"|Select-Object ProcessId,ParentProcessId,CreationDate,ExecutablePath)
 $r.status='staged-awaiting-installed-runtime-and-performance'
} catch {$r.status='failed-preserved-for-reconciliation';$r.error=$_.Exception.Message;throw}
finally {$r.afterFree=@(Get-PSDrive C,F|Select-Object Name,Free);$r|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $receipt -Encoding utf8}
