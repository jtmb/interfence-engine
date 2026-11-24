# User-authorized retirement of only the obsolete Strata Q4_K_XL asset.
# No recursive deletes, model loads, service changes, or unrelated cleanup.
$ErrorActionPreference='Stop'
$modelId='qwen3.6-35b-a3b-ud-q4_k_xl'
$modelRoot='F:\Strata-data\models\qwen3.6-35b-a3b-ud-q4_k_xl'
$packRoot='F:\Strata-data\packs\qwen36-ud-q4_k_xl'
$weights=Join-Path $modelRoot 'Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf'
$receipt='D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen\strata-qwen36-asset-removal.json'
if(Test-Path -LiteralPath $receipt) {throw 'Existing retirement evidence is protected.'}
$catalog=Get-Content -LiteralPath 'D:\Codex\strata\models.json' -Raw|ConvertFrom-Json
if($catalog.models.PSObject.Properties.Name -contains $modelId) {throw 'Model still registered.'}
$download=Get-Content -LiteralPath 'D:\Codex\strata\delivery-20261029\qwen36-download.json' -Raw|ConvertFrom-Json
if($download.path -ne $weights -or $download.bytes -ne 22853663008 -or
   $download.sha256 -ne '55983c5a75a1ab969824077b3bb3de4146e82a9234072b48ad4e8f92ad3fe9f1' -or
   $download.state -ne 'verified') {throw 'Acquisition identity differs; preserved.'}
function Assert-NoUse {
    if(Get-NetTCPConnection -State Listen -LocalPort 8082,19082 -ErrorAction SilentlyContinue) {throw 'Controller/backend running; preserved.'}
    if(Get-CimInstance Win32_Process|Where-Object {$_.Name -in 'strata.exe','strata-vision.exe','strata-vision-hip.exe','llama-server.exe' -or
        ($_.CommandLine -and ($_.CommandLine.Contains($weights) -or $_.CommandLine.Contains($packRoot)))}) {throw 'Inference process or direct asset consumer remains; preserved.'}
    $loaded=(Invoke-RestMethod -Uri 'http://127.0.0.1:1234/api/v0/models' -TimeoutSec 5).data|Where-Object {$_.state -ne 'not-loaded'}
    if($loaded) {throw 'LM Studio has a loaded or unknown model state; preserved.'}
    foreach($entry in $catalog.models.PSObject.Properties) {
        $profile=Get-Content -LiteralPath $entry.Value.profile -Raw
        if($profile.Contains($weights) -or $profile.Contains($packRoot)) {throw 'Another registered profile shares retired assets; preserved.'}
    }
}
Assert-NoUse
$files=@(Get-ChildItem -LiteralPath $modelRoot -File)
if($files.Count -ne 1 -or $files[0].FullName -ne $weights -or $files[0].Length -ne 22853663008) {throw 'Model folder differs; preserved.'}
$files+=@(Get-ChildItem -LiteralPath $packRoot -File -Recurse)
foreach($file in $files) {
    $resolved=(Resolve-Path -LiteralPath $file.FullName).ProviderPath
    if(-not($resolved.StartsWith($modelRoot+'\',[StringComparison]::OrdinalIgnoreCase) -or $resolved.StartsWith($packRoot+'\',[StringComparison]::OrdinalIgnoreCase))) {throw 'Resolved target escaped its explicit asset roots.'}
    for($node=$file;$null -ne $node;$node=$node.Parent) {
        if($node.Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Reparse point found; preserved.'}
    }
    $exclusive=[IO.File]::Open($resolved,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::None)
    $exclusive.Dispose()
}
$before=(Get-Volume -DriveLetter F).SizeRemaining
$record=[ordered]@{state='prepared';retired=$modelId;user_authorized=$true;registered_profiles_share_assets=$false;
    controller_running=$false;lmstudio_loaded_models=0;removed=@();planned=@($files|ForEach-Object {@{path=$_.FullName;bytes=$_.Length}});
    regeneration='Pinned acquire_qwen36.py constants and verified qwen36-download.json; acquisition is disabled to prevent accidental reinstatement.';
    retained=@('D:\Codex\strata\profiles\qwen36-q4.json: small retired profile recipe, not registered',
    'D:\Codex\strata\runtime\backend-config.json: stopped helper witness, no process, not a registered model',
    'D:\Codex\strata\runtime\load-guard-qwen3.6-35b-a3b-ud-q4_k_xl-1793288963456.json: original failure evidence')}
$record|ConvertTo-Json -Depth 8|Set-Content -LiteralPath $receipt -Encoding utf8
foreach($file in $files) {
    Assert-NoUse
    Remove-Item -LiteralPath $file.FullName -ErrorAction Stop
    if(Test-Path -LiteralPath $file.FullName) {throw 'Removal not confirmed.'}
    $record.removed+=@{path=$file.FullName;bytes=$file.Length}
    $record|ConvertTo-Json -Depth 8|Set-Content -LiteralPath $receipt -Encoding utf8
}
# Remove only now-empty, explicitly contained asset directories, deepest first.
foreach($directory in @((Join-Path $packRoot 'tokenizer'),$packRoot,$modelRoot)) {
    if(Test-Path -LiteralPath $directory) {
        if(@(Get-ChildItem -LiteralPath $directory -Force).Count) {throw 'Asset directory is not empty; preserved.'}
        Remove-Item -LiteralPath $directory -ErrorAction Stop
    }
}
$record.state='removed';$record.removed_bytes=($record.removed|Measure-Object -Property bytes -Sum).Sum
$record.windows_F_free_bytes_before=$before;$record.windows_F_free_bytes_after=(Get-Volume -DriveLetter F).SizeRemaining
$record|ConvertTo-Json -Depth 8|Set-Content -LiteralPath $receipt -Encoding utf8
$record|ConvertTo-Json -Depth 8
