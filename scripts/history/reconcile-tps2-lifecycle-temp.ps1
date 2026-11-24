param([Parameter(Mandatory)][ValidatePattern('^strata-tps2-[a-z0-9-]+$')][string]$ReceiptName)
$ErrorActionPreference='Stop'
$root='F:\Lean-AMD\strata\state\tmp'
$source="F:\Lean-AMD\evidence\$ReceiptName.json"
$out="F:\Lean-AMD\evidence\$ReceiptName-temp-cleanup.json"
if(Test-Path -LiteralPath $out) {throw 'Preserve existing cleanup receipt; no retry'}
$proof=Get-Content -LiteralPath $source -Raw|ConvertFrom-Json
if($proof.status -ne 'passed' -or $proof.healthAfterUnload.loaded -or $proof.engineChildrenAfterUnload.Count -or $proof.modelProcessesAfterStop.Count) {throw 'Positive lifecycle retirement missing'}
$protected=@('F:\Lean-AMD\strata\state\tmp\comgr-24020-2-475605')
foreach($file in @('strata-tps2-cleanup-retained.json','strata-tps2-restoration-unproven-temp.json')) {$protected+=@((Get-Content -LiteralPath "F:\Lean-AMD\evidence\$file" -Raw|ConvertFrom-Json).paths.path)}
$record=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');owner='01a18130-9906-7300-bbbb-c95240186afe';root=$root;proof=$source;regeneration='Existing Strata batch start and native OpenCode/cancellation/restart acceptance commands recorded in the linked lifecycle evidence';removed=@();retained=@();removedBytes=0}
try {
 foreach($model in @($proof.beforeModelProcesses)+@($proof.afterModelProcesses)) {
  $engineId=[int]$model.ProcessId
  if($model.ExecutablePath -ne 'F:\Lean-AMD\strata\candidate-0.1.52\engine\strata.exe' -or $model.ParentProcessId -notin @($proof.beforePID,$proof.afterPID)) {throw 'Owned engine provenance mismatch'}
  $born=([DateTimeOffset]$model.CreationDate).UtcDateTime
  foreach($dir in @(Get-ChildItem -LiteralPath $root -Directory -Force|Where-Object Name -like "comgr-$engineId-*")) {
   $path=$dir.FullName
   try {
    if($protected -contains $path) {throw 'Earlier protected/refused exact target'}
    if(Get-Process -Id $engineId -ErrorAction SilentlyContinue) {throw 'Engine PID remains live or reused'}
    if((Resolve-Path -LiteralPath $path).ProviderPath -cne $path -or -not $path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) {throw 'Containment mismatch'}
    if($dir.CreationTimeUtc -lt $born -or $dir.CreationTimeUtc -gt (Get-Item -LiteralPath $source).LastWriteTimeUtc) {throw 'Scratch creation outside proven owned process lifetime'}
    $items=@($dir)+@(Get-ChildItem -LiteralPath $path -Recurse -Force)
    if(@($items|Where-Object {$_.Attributes -band [IO.FileAttributes]::ReparsePoint}).Count) {throw 'Reparse point'}
    if(@($items|Where-Object {-not $_.PSIsContainer}).Count) {throw 'Nonempty output may contain unique evidence'}
    if(@(Get-CimInstance Win32_Process|Where-Object {$_.ProcessId -ne $PID -and $_.CommandLine -like "*$path*"}).Count) {throw 'Active process reference'}
    foreach($item in @($items|Sort-Object {$_.FullName.Length} -Descending)) {Remove-Item -LiteralPath $item.FullName -Force -ErrorAction Stop;$record.removed+=@{path=$item.FullName;bytes=0}}
   } catch {$record.retained+=@{path=$path;reason=$_.Exception.Message}}
  }
 }
} finally {$record.windowsFree=@(Get-PSDrive C,F|Select-Object Name,Free);$record|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $out -Encoding utf8}
[pscustomobject]@{removedEntries=$record.removed.Count;removedBytes=0;retained=$record.retained}
