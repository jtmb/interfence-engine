param([Parameter(Mandatory)][string]$Label)
$ErrorActionPreference='Stop'
if ($Label -notmatch '^tps2-[a-z0-9-]+$') {throw 'Invalid experiment label'}
$root='F:\Lean-AMD\strata\state\tmp'
$protectedPaths=@('F:\Lean-AMD\strata\state\tmp\comgr-24020-2-475605')
$retainedReceipt='F:\Lean-AMD\evidence\strata-tps2-cleanup-retained.json'
if(Test-Path -LiteralPath $retainedReceipt) {$protectedPaths+=@((Get-Content -LiteralPath $retainedReceipt -Raw|ConvertFrom-Json).paths.path)}
$unprovenReceipt='F:\Lean-AMD\evidence\strata-tps2-restoration-unproven-temp.json'
if(Test-Path -LiteralPath $unprovenReceipt) {$protectedPaths+=@((Get-Content -LiteralPath $unprovenReceipt -Raw|ConvertFrom-Json).paths.path)}
$receiptPath="F:\Lean-AMD\evidence\strata-$Label-temp-cleanup.json"
if(Test-Path -LiteralPath $receiptPath) {throw 'Cleanup receipt exists; do not replay protected targets'}
$run=Get-Content -LiteralPath "F:\Lean-AMD\evidence\strata-$Label.json" -Raw|ConvertFrom-Json
$modelRetired=$run.model_unloaded -and -not $run.healthAfterUnload.loaded
if((-not $run.server_stopped -and -not $modelRetired) -or @($run.children_after_unload).Count) {throw 'Experiment model ownership not retired'}
$ids=@($run.samples.processes | Where-Object name -eq 'strata.exe' | Select-Object -ExpandProperty pid -Unique)
$r=[ordered]@{label=$Label;root=$root;regeneration='HIP runtime recreates these empty scratch directories during recorded experiment.py invocation';removed=@();retained=@();removedBytes=0;utc=[DateTime]::UtcNow.ToString('o')}
try {
    foreach($engineId in $ids) {
        if(Get-Process -Id $engineId -ErrorAction SilentlyContinue) {throw "Engine PID still live/reused; preserve $engineId scratch"}
        foreach($dir in @(Get-ChildItem -LiteralPath $root -Directory -Force | Where-Object Name -like "comgr-$engineId-*")) {
            $path=$dir.FullName
            if($protectedPaths -contains $path -or $dir.CreationTimeUtc -lt ([DateTime]$run.utc).ToUniversalTime()) {
                $r.retained+=@{path=$path;reason='Earlier protected/refused tree or not created during this experiment'};continue
            }
            if((Resolve-Path -LiteralPath $path).ProviderPath -ne $path -or -not $path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) {throw 'Containment mismatch'}
            $items=@($dir)+@(Get-ChildItem -LiteralPath $path -Recurse -Force)
            if(@($items|Where-Object {$_.Attributes -band [IO.FileAttributes]::ReparsePoint}).Count) {throw 'Reparse point retained'}
            if(@($items|Where-Object {-not $_.PSIsContainer}).Count) {$r.retained+=@{path=$path;reason='Nonempty compiler output may contain unique failure evidence'};continue}
            $refs=@(Get-CimInstance Win32_Process|Where-Object {$_.ProcessId -ne $PID -and $_.CommandLine -like "*$path*"})
            if($refs.Count) {$r.retained+=@{path=$path;reason='Active process reference'};continue}
            foreach($item in @($items|Sort-Object {$_.FullName.Length} -Descending)) {Remove-Item -LiteralPath $item.FullName -Force -ErrorAction Stop; $r.removed+=@{path=$item.FullName;bytes=0}}
        }
    }
} finally {
    $r.windowsFree=@(Get-PSDrive C,F|Select-Object Name,Free)
    $r|ConvertTo-Json -Depth 5|Set-Content -LiteralPath $receiptPath -Encoding utf8
}
$r|ConvertTo-Json -Depth 5
