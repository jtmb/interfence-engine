$ErrorActionPreference='Stop'
$strataRoot=(Resolve-Path -LiteralPath 'F:\Lean-AMD').Path
$strataReceipt='F:\Lean-AMD\evidence\strata-output-reconciliation.json'
if(Test-Path -LiteralPath $strataReceipt){throw 'Preserve existing reconciliation receipt'}
$strataRecord=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');owner='01a18130-9906-7300-bbbb-c95240186afe';root=$strataRoot;removed=@();retained=@();windowsBefore=@(Get-PSDrive C,F|Select-Object Name,Free);linuxFilesystemRecoveryBytes=0}
function Assert-OwnedPath([string]$Path) {
    $strataResolved=(Resolve-Path -LiteralPath $Path).Path
    if(-not $strataResolved.StartsWith($strataRoot+'\',[StringComparison]::OrdinalIgnoreCase)) {throw "Containment failed: $Path"}
    $strataItems=@(Get-Item -LiteralPath $strataResolved -Force)+@(Get-ChildItem -LiteralPath $strataResolved -Recurse -Force -ErrorAction Stop)
    if(@($strataItems|Where-Object {$_.Attributes -band [IO.FileAttributes]::ReparsePoint}).Count -ne 0) {throw "Reparse path preserved: $Path"}
    if(Test-Path -LiteralPath (Join-Path $strataRoot '.git')) {throw 'Unexpected source repository at output root'}
    if(@($strataItems|Where-Object {$_.Name -eq '.git'}).Count -ne 0) {throw "Tracked repository preserved: $Path"}
    foreach($strataFile in ($strataItems|Where-Object {-not $_.PSIsContainer})) {
        $strataHandle=[IO.File]::Open($strataFile.FullName,[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::None)
        $strataHandle.Dispose()
    }
    $strataResolved
}
function Remove-Owned([string]$Path,[string]$Reason,[string]$Regeneration) {
    if(-not(Test-Path -LiteralPath $Path)) {return}
    try {
        $strataResolved=Assert-OwnedPath $Path
        $strataItem=Get-Item -LiteralPath $strataResolved -Force
        $strataBytes=if($strataItem.PSIsContainer) { [long](Get-ChildItem -LiteralPath $strataResolved -Recurse -Force -File|Measure-Object Length -Sum).Sum } else {$strataItem.Length}
        if($strataItem.PSIsContainer) {Remove-Item -LiteralPath $strataResolved -Recurse -Force} else {Remove-Item -LiteralPath $strataResolved -Force}
        $strataRecord.removed+=@{path=$strataResolved;bytes=$strataBytes;reason=$Reason;regeneration=$Regeneration}
    } catch {$strataRecord.retained+=@{path=$Path;reason=$_.Exception.Message;rule='Safety refusal; no alternate deletion attempted'}}
}
try {
    $strataProcesses=@(Get-CimInstance Win32_Process)
    if(@($strataProcesses|Where-Object { $_.ProcessId -ne $PID -and ($_.CommandLine -like '*inspect_retired_wsl.py*' -or $_.CommandLine -like '*diagnose_wsl_reader.py*' -or $_.Name -eq 'opencode.exe') }).Count -ne 0) {throw 'A consumer is still active; cleanup not started'}
    $strataPreserved=Get-Content -LiteralPath 'F:\Lean-AMD\evidence\strata-retired-wsl-preservation-bounded.json' -Raw|ConvertFrom-Json
    if(-not $strataPreserved.preservation.verified -or -not $strataPreserved.readerBoundaryGate.passed -or -not(Test-Path -LiteralPath 'F:\Lean-AMD\wsl\ext4.vhdx')) {throw 'Original/preservation proof absent'}
    if(-not(Test-Path -LiteralPath 'F:\Lean-AMD\strata\research\wsl-reader-original-witness.bin') -or -not(Test-Path -LiteralPath 'F:\Lean-AMD\strata\research\wsl-reader-archive-witness.bin')) {throw 'Minimal failed-reader witnesses absent'}
    Remove-Owned 'F:\Lean-AMD\evidence\retired-lean-wsl-unique-preservation.tar.gz' 'Rejected reproducible archive; original image and independently verified replacement plus minimal failure witnesses survive' 'inspect_retired_wsl.py --preserve --reviewed without --bounded (original reader boundary failure preserved)'
    Remove-Owned 'F:\Lean-AMD\strata\inspection-deps' 'Read-only inspection consumer finished; source, wheel hashes, successful archive and failure witnesses survive' 'Bundled Python pip --target inspection-deps --only-binary=:all: dissect.hypervisor==3.21 dissect.extfs==3.15; dependency versions/URLs/hashes in strata-wsl-parser-install-report.json'
    foreach($strataBinding in @('F:\Lean-AMD\strata\state\tmp\.bun-403585890-3cba9b8dc4fa4e45.node','F:\Lean-AMD\strata\state\tmp\.bun-403585890-ec0fa178f1aa34c.dll')) {
        Remove-Owned $strataBinding 'Owned native OpenCode extraction; task consumers exited; installed executable and real task evidence survive' 'Start the pinned installed OpenCode with TEMP under F:\Lean-AMD\strata\state\tmp; embedded bindings are re-extracted'
    }
    $strataProtectedEmpty='F:\Lean-AMD\strata\state\tmp\comgr-24020-2-475605'
    $strataRecord.retained+=@{path=$strataProtectedEmpty;bytes=0;reason='Earlier nonempty-directory safety refusal protects this exact tree; preserved without deletion retry'}
    foreach($strataDir in (Get-ChildItem -LiteralPath 'F:\Lean-AMD\strata\state\tmp' -Directory -Force)) {
        if($strataDir.FullName -eq $strataProtectedEmpty) {continue}
        if($strataDir.Name -notmatch '^comgr-(\d+)-') {$strataRecord.retained+=@{path=$strataDir.FullName;reason='Unexpected temp ownership; preserved'};continue}
        $strataOldPID=[int]$Matches[1]
        if(Get-Process -Id $strataOldPID -ErrorAction SilentlyContinue) {$strataRecord.retained+=@{path=$strataDir.FullName;reason="PID $strataOldPID currently exists; inactivity not proven"};continue}
        if(@(Get-ChildItem -LiteralPath $strataDir.FullName -Recurse -Force -File).Count -ne 0) {$strataRecord.retained+=@{path=$strataDir.FullName;reason='Nonempty JIT tree; unique data not classified'};continue}
        Remove-Owned $strataDir.FullName 'Empty owned JIT tree; original engine PID exited' 'Strata HIP runtime recreates these temporary directories'
    }
    $strataLinuxRefs=Get-Content -LiteralPath 'F:\Lean-AMD\evidence\strata-linux-generated-references.json' -Raw|ConvertFrom-Json
    $strataGen=Get-Content -LiteralPath 'F:\Lean-AMD\evidence\strata-linux-generated-preservation.json' -Raw|ConvertFrom-Json
    if(-not $strataLinuxRefs.passed -or -not $strataGen.verified -or (Get-FileHash -LiteralPath $strataGen.archive).Hash.ToLowerInvariant() -ne $strataGen.archiveSHA256) {throw 'Linux reference or unique-input proof failed'}
    if(-not(Test-Path -LiteralPath 'F:\Strata-data\lean-qwenflash-audit\exllamav3') -or -not(Test-Path -LiteralPath 'F:\Lean-AMD\build-extensions.sh')) {throw 'Protected source or regeneration recipe absent'}
    $strataWindowsRefs=@($strataProcesses|Where-Object {$_.ProcessId -ne $PID -and ($_.CommandLine -like '*F:\Lean-AMD\generated*' -or $_.CommandLine -like '*/mnt/f/Lean-AMD/generated*')})
    if($strataWindowsRefs.Count -ne 0) {throw 'Windows process references generated outputs'}
    foreach($strataEntry in $strataGen.files) {
        if((Get-FileHash -LiteralPath $strataEntry.path).Hash.ToLowerInvariant() -ne $strataEntry.sha256) {throw "Generated input changed: $($strataEntry.path)"}
    }
    # Deny any WSL writer for this brief removal; the retired distribution remains stopped and preserved.
    $strataImageLock=[IO.File]::Open('F:\Lean-AMD\wsl\ext4.vhdx',[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
    try {Remove-Owned 'F:\Lean-AMD\generated' 'Retired Linux compiler products; unique source/IR/logs archived and verified, original port source survives, Ubuntu /proc has no references' $strataGen.regeneration}
    finally {$strataImageLock.Dispose()}
    $strataRecord.retained+=@{path='F:\Lean-AMD\strata\candidate-0.1.52';reason='Required installed user runtime consumed by existing Strata launcher; remove only after replacement/retirement'}
    $strataRecord.retained+=@{path=$strataPreserved.preservation.path;bytes=$strataPreserved.preservation.bytes;reason='Verified minimal unique Linux configuration/failure logs and seven package files with unmatched provenance; required preservation before retiring original environment'}
    $strataRecord.retained+=@{path='F:\Lean-AMD\wsl\ext4.vhdx';bytes=35180773376;reason='Registered stopped environment; unique preservation complete, final unregister/delete approval not carried in handoff'}
    $strataRecord.retained+=@{path='F:\Lean-AMD\strata\opencode\data';reason='Unique native coding chat/session history and snapshots for reopen validation; original chats are protected'}
} finally {
    $strataRecord.windowsAfter=@(Get-PSDrive C,F|Select-Object Name,Free)
    $strataRecord.removedLogicalBytes=[long]($strataRecord.removed|Measure-Object bytes -Sum).Sum
    $strataRecord|ConvertTo-Json -Depth 8|Set-Content -LiteralPath $strataReceipt -Encoding UTF8
}
[pscustomobject]@{removedBytes=$strataRecord.removedLogicalBytes;removedPaths=$strataRecord.removed.Count;retained=$strataRecord.retained.Count}|ConvertTo-Json
