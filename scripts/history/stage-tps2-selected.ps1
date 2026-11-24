param([switch]$ResumeFileMove)
$ErrorActionPreference='Stop'
$root='F:\Lean-AMD\strata'
$path="$root\strata-coder-uncensored-latest.json"
$pending="$root\strata-coder-uncensored.tps2-pending.json"
$receipt='F:\Lean-AMD\evidence\strata-tps2-selected-stage.json'
if($ResumeFileMove) {
 $failed=Get-Content -LiteralPath $receipt -Raw|ConvertFrom-Json
 if($failed.status -ne 'failed-preserved-for-reconciliation' -or $failed.error -notlike '*path is empty*') {throw 'Not the reviewed file-overload failure; preserve state'}
 $receipt='F:\Lean-AMD\evidence\strata-tps2-selected-stage-resume.json'
}
if(Test-Path -LiteralPath $receipt) {throw 'Selection receipt exists; inspect instead of replaying'}
$original=Get-Content 'F:\Lean-AMD\evidence\strata-tps2-original-config.json' -Raw|ConvertFrom-Json
if((Get-FileHash -LiteralPath $path).Hash -ne $original.sha256 -or (Get-FileHash -LiteralPath $original.backup).Hash -ne $original.sha256) {throw 'Original/working config changed; preserved'}
if(Get-CimInstance Win32_Process -Filter "Name='strata.exe'") {throw 'Another model is still loaded; preserve its workload'}
$free=@(Get-PSDrive C,F)
if(($free|Where-Object Name -eq 'C').Free -lt 15GB -or ($free|Where-Object Name -eq 'F').Free -lt (15GB+100MB)) {throw 'Startup storage floor failed'}
$r=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');status='staging-for-installed-verification';source=$path;recovery=$original.backup;beforeSHA256=$original.sha256;beforeFree=@($free|Select-Object Name,Free)}
try {
 & "$root\strata-latest.ps1" -Action Stop
 if(Get-NetTCPConnection -LocalPort 8082 -State Listen -ErrorAction SilentlyContinue) {throw 'Existing supervisor has not retired'}
 $cfg=Get-Content -LiteralPath $path -Raw|ConvertFrom-Json
 $cfg.env.STRATA_RESIDENT_PIN='1'
 $cfg.env|Add-Member -NotePropertyName STRATA_SH_STREAM -NotePropertyValue '0' -Force
 if($cfg.args -contains '--pcie-frac') {$cfg.args[[array]::IndexOf($cfg.args,'--pcie-frac')+1]='1.0'} else {$cfg.args+=@('--pcie-frac','1.0')}
 if($cfg.args[[array]::IndexOf($cfg.args,'--prefill')+1] -ne 'auto') {throw 'Preserve original automatic prefill'}
 $expected=$cfg|ConvertTo-Json -Depth 6
 if(Test-Path -LiteralPath $pending) {
  if(-not $ResumeFileMove -or ((Get-Content -LiteralPath $pending -Raw|ConvertFrom-Json|ConvertTo-Json -Depth 6) -cne $expected)) {throw 'Unexpected pending source; preserve it'}
 } else {$expected|Set-Content -LiteralPath $pending -Encoding utf8}
 foreach($target in @($pending,$path)) {
  $resolved=(Resolve-Path -LiteralPath $target).ProviderPath
  if($resolved -cne $target -or -not $resolved.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase) -or ((Get-Item -LiteralPath $target).Attributes -band [IO.FileAttributes]::ReparsePoint)) {throw 'Source move containment failed'}
 }
 [IO.File]::Move($pending,$path,$true)
 $r.afterSHA256=(Get-FileHash -LiteralPath $path).Hash
 $r.changed=@('STRATA_RESIDENT_PIN=1 for the existing4GiB copy','--pcie-frac1.0','STRATA_SH_STREAM=0 explicitly; failed overlap candidate excluded')
 & "$root\strata-latest.ps1" -Action Start
 & "$root\test-installed-runtime.ps1" -ReceiptName strata-tps2-installed-lifecycle
 $r.status='installed-lifecycle-passed-awaiting-final-performance'
} catch {
 $r.status='failed-preserved-for-reconciliation';$r.error=$_.Exception.Message
 throw
} finally {
 $r.afterFree=@(Get-PSDrive C,F|Select-Object Name,Free)
 $r|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $receipt -Encoding utf8
}
