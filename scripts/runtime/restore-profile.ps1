$ErrorActionPreference='Stop'
$root='D:\Codex\strata'
$path=Join-Path $root 'strata-coder-uncensored-latest.json'
$backup=Join-Path $root 'recovery\strata-coder-uncensored.pre-tps2.json'
$pending=Join-Path $root 'strata-coder-uncensored.rollback-pending.json'
$original='267C2331E05579751949E89907D33BEBD25901E4D2EA77FB936676267883EDCB'
$qualified='FC6E84E8E6F8AC335A669D0ED88DF61A202B3725A8F86564E4F79CA1E7206C24'
if((Get-FileHash -LiteralPath $backup).Hash -ne $original) {throw 'Recovery source changed; preserve it'}
$recoveryText=[IO.File]::ReadAllText($backup).Replace('F:\\Lean-AMD\\strata','D:\\Codex\\strata')
$recoveryBytes=[Text.Encoding]::UTF8.GetBytes($recoveryText)
$sha=[Security.Cryptography.SHA256]::Create()
try {$restored=([BitConverter]::ToString($sha.ComputeHash($recoveryBytes))).Replace('-','')} finally {$sha.Dispose()}
$current=(Get-FileHash -LiteralPath $path).Hash
if($current -eq $restored) {Write-Host 'Previous buffered4GiB profile is already selected.';exit 0}
if($current -ne $qualified -or (Test-Path -LiteralPath $pending)) {throw 'Unexpected profile edit or pending recovery; preserve for review'}
foreach($item in @('D:\Codex',$root,$path,$backup)) {if((Get-Item -LiteralPath $item).Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Recovery path is a reparse point'}}
if((Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='D:'").VolumeSerialNumber -ne 'BC35429A') {throw 'Owned volume mismatch'}
& (Join-Path $PSScriptRoot 'strata-latest.ps1') -Action Stop
if(Get-CimInstance Win32_Process -Filter "Name='strata.exe'") {throw 'An active model remains; preserve it'}
if((Get-FileHash -LiteralPath $path).Hash -ne $qualified) {throw 'Concurrent profile edit preserved'}
[IO.File]::WriteAllBytes($pending,$recoveryBytes)
if((Resolve-Path -LiteralPath $pending).ProviderPath -cne $pending -or (Get-FileHash -LiteralPath $pending).Hash -ne $restored) {throw 'Pending recovery identity mismatch'}
Move-Item -LiteralPath $pending -Destination $path -Force
Write-Host 'Previous buffered4GiB profile restored with D: runtime paths. Start the existing batch when ready.'
