param([ValidatePattern('^tps2-[a-z0-9-]+$')][string]$Label='tps2-graph-pinpcie')
$ErrorActionPreference='Stop'
$root='F:\Lean-AMD\strata\state\tmp'
$receipt=if($Label -eq 'tps2-graph-pinpcie') {'F:\Lean-AMD\evidence\strata-tps2-bindings-cleanup.json'} else {"F:\Lean-AMD\evidence\strata-$Label-bindings-cleanup.json"}
if(Test-Path -LiteralPath $receipt) {throw 'Receipt exists; no retry'}
$taskProof="F:\Lean-AMD\evidence\strata-opencode-$Label.json"
$reopenProof="F:\Lean-AMD\evidence\strata-opencode-$Label-reopen.json"
$task=Get-Content -LiteralPath $taskProof -Raw|ConvertFrom-Json
$reopen=Get-Content -LiteralPath $reopenProof -Raw|ConvertFrom-Json
if($task.status -ne 'completed-task' -or -not $reopen.passed -or -not $reopen.reopenServerExited) {throw 'Native consumers not complete'}
if(@(Get-CimInstance Win32_Process -Filter "Name='opencode.exe'").Count) {throw 'Native consumer remains active'}
if(-not(Test-Path -LiteralPath $task.executable) -or -not(Test-Path -LiteralPath (Join-Path $task.project 'cache.py'))) {throw 'Regeneration source or unique project missing'}
$items=@(@{name='.bun-403585890-3cba9b8dc4fa4e45.node';bytes=518144},@{name='.bun-403585890-ec0fa178f1aa34c.dll';bytes=6342184})
$r=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');owner='01a18130-9906-7300-bbbb-c95240186afe';root=$root;proof=@($taskProof,$reopenProof);regeneration='Start the pinned native OpenCode executable with process TEMP=F:\Lean-AMD\strata\state\tmp; embedded bindings are re-extracted (already observed after prior successful removal)';executableSHA256=(Get-FileHash -LiteralPath $task.executable).Hash;removed=@();retained=@();removedBytes=0;beforeFree=@(Get-PSDrive C,F|Select-Object Name,Free)}
try {
 foreach($entry in $items) {
  $path=Join-Path $root $entry.name
  if(-not(Test-Path -LiteralPath $path)) {continue}
  try {
   if((Resolve-Path -LiteralPath $path).Path -ne $path -or -not $path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) {throw 'Containment mismatch'}
   $file=Get-Item -LiteralPath $path -Force
   if($file.PSIsContainer -or $file.Length -ne $entry.bytes -or ($file.Attributes -band [IO.FileAttributes]::ReparsePoint)) {throw 'Extraction identity mismatch'}
   if($file.CreationTimeUtc -gt (Get-Item -LiteralPath $taskProof).LastWriteTimeUtc) {throw 'Extraction newer than completed native consumer'}
   if(Test-Path -LiteralPath 'F:\Lean-AMD\.git') {throw 'Unexpected tracked output root'}
   if(@(Get-CimInstance Win32_Process|Where-Object {$_.ProcessId -ne $PID -and $_.CommandLine -like "*$path*"}).Count) {throw 'Active command reference'}
   $handle=[IO.File]::Open($path,[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
   $handle.Dispose()
   $hash=(Get-FileHash -LiteralPath $path).Hash
   Remove-Item -LiteralPath $path -Force -ErrorAction Stop
   $r.removed+=@{path=$path;bytes=$file.Length;sha256=$hash};$r.removedBytes+=$file.Length
  } catch {$r.retained+=@{path=$path;reason=$_.Exception.Message;rule='Exact failed-check target remains protected; no alternate removal'}}
 }
} finally {$r.afterFree=@(Get-PSDrive C,F|Select-Object Name,Free);$r|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $receipt -Encoding utf8}
$r|ConvertTo-Json -Depth 6
