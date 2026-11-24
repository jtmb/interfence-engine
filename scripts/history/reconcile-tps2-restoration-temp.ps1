$ErrorActionPreference='Stop'
$root='F:\Lean-AMD\strata\state\tmp'
$proofPath='F:\Lean-AMD\evidence\strata-tps2-default-restored.json'
$receiptPath='F:\Lean-AMD\evidence\strata-tps2-restoration-temp-cleanup.json'
if(Test-Path -LiteralPath $receiptPath) {throw 'Receipt exists; no deletion retry'}
$proof=Get-Content -LiteralPath $proofPath -Raw|ConvertFrom-Json
if($proof.status -ne 'original-default-restored-ready-unloaded' -or $proof.health.loaded) {throw 'Positive unload proof missing'}
$owner=@($proof.modelProcesses)
if($owner.Count -ne 1 -or $owner[0].ExecutablePath -ne 'F:\Lean-AMD\strata\candidate-0.1.52\engine\strata.exe') {throw 'Owned engine identity mismatch'}
$engineId=[int]$owner[0].ProcessId
$born=([DateTimeOffset]$owner[0].CreationDate).UtcDateTime
if(Get-Process -Id $engineId -ErrorAction SilentlyContinue) {throw 'Recorded PID still live or reused'}
if((Get-FileHash -LiteralPath 'F:\Lean-AMD\strata\recovery\strata-coder-uncensored.pre-tps2.json').Hash -ne $proof.expectedSHA256) {throw 'Regeneration source changed'}
$protected=@('F:\Lean-AMD\strata\state\tmp\comgr-24020-2-475605')
$protected+=@((Get-Content -LiteralPath 'F:\Lean-AMD\evidence\strata-tps2-cleanup-retained.json' -Raw|ConvertFrom-Json).paths.path)
$r=[ordered]@{owner='01a18130-9906-7300-bbbb-c95240186afe';root=$root;proof=$proofPath;utc=[DateTime]::UtcNow.ToString('o');regeneration='strata-latest.ps1 -Action Start followed by the existing unload tool; HIP recreates empty compiler scratch';removed=@();retained=@();removedBytes=0}
try {
 foreach($dir in @(Get-ChildItem -LiteralPath $root -Directory -Force|Where-Object Name -like "comgr-$engineId-*")) {
  $path=$dir.FullName
  try {
   if($protected -contains $path) {throw 'Earlier protected/refused target'}
   if((Resolve-Path -LiteralPath $path).ProviderPath -ne $path -or -not $path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) {throw 'Containment mismatch'}
   if($dir.CreationTimeUtc -lt $born -or $dir.CreationTimeUtc -gt $born.AddMinutes(2)) {throw 'Creation time does not match recorded owned startup'}
   $items=@($dir)+@(Get-ChildItem -LiteralPath $path -Recurse -Force)
   if(@($items|Where-Object {$_.Attributes -band [IO.FileAttributes]::ReparsePoint}).Count) {throw 'Reparse point'}
   if(@($items|Where-Object {-not $_.PSIsContainer}).Count) {throw 'Nonempty compiler output may hold unique evidence'}
   if(@(Get-CimInstance Win32_Process|Where-Object {$_.ProcessId -ne $PID -and $_.CommandLine -like "*$path*"}).Count) {throw 'Active process reference'}
   foreach($item in @($items|Sort-Object {$_.FullName.Length} -Descending)) {Remove-Item -LiteralPath $item.FullName -Force -ErrorAction Stop;$r.removed+=@{path=$item.FullName;bytes=0}}
  } catch {$r.retained+=@{path=$path;reason=$_.Exception.Message}}
 }
} finally {$r.windowsFree=@(Get-PSDrive C,F|Select-Object Name,Free);$r|ConvertTo-Json -Depth 6|Set-Content -LiteralPath $receiptPath -Encoding utf8}
$r|ConvertTo-Json -Depth 6
