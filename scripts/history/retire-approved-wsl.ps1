$ErrorActionPreference = 'Stop'
$root = 'F:\Lean-AMD'
$target = 'F:\Lean-AMD\wsl\ext4.vhdx'
$archive = 'F:\Lean-AMD\evidence\retired-lean-wsl-unique-preservation-verified.tar.gz'
$receiptPath = 'F:\Lean-AMD\evidence\strata-wsl-retirement-approved.json'
if (Test-Path -LiteralPath $receiptPath) { throw 'Receipt already exists; do not replay retirement.' }
$receipt = [ordered]@{utc=[DateTime]::UtcNow.ToString('o'); authorization='User approved the pending explicit Lean-AMD-only unregistration request'; command=@('wsl.exe','--unregister','Lean-AMD'); target=$target; status='preflight'; removedBytes=0}
function Get-Distros {
    @(Get-ChildItem 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Lxss' | ForEach-Object {
        $p = Get-ItemProperty -LiteralPath $_.PSPath
        [pscustomobject]@{key=$_.PSChildName; name=$p.DistributionName; base=$p.BasePath}
    })
}
function Get-WslList {
    $list = (& wsl.exe --list --verbose 2>&1 | Out-String) -replace "`0", ''
    if ($LASTEXITCODE -ne 0) { throw 'WSL enumeration failed.' }
    $list
}
try {
    $disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='F:'"
    if ($disk.VolumeSerialNumber -ne '1AF2BC8A' -or $disk.FileSystem -ne 'NTFS') { throw 'Owned volume identity mismatch.' }
    $resolved = (Resolve-Path -LiteralPath $target).ProviderPath
    if ($resolved -cne $target -or -not $resolved.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Target containment mismatch.' }
    foreach ($p in @($root, (Split-Path $target), $target)) {
        if ((Get-Item -LiteralPath $p -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Reparse point: $p" }
    }
    $before = Get-Item -LiteralPath $target
    if ($before.Length -ne 35180773376 -or $before.LastWriteTimeUtc.Ticks -ne ([DateTime]'2026-10-25T09:23:27.9020949Z').ToUniversalTime().Ticks) { throw 'Image changed since preservation.' }
    $siblings = @(Get-ChildItem -LiteralPath (Split-Path $target) -Force)
    if ($siblings.Count -ne 1 -or $siblings[0].Name -ne 'ext4.vhdx') { throw 'Unexpected contents in registered base.' }
    $manifest = Get-Content -LiteralPath "$root\evidence\strata-retired-wsl-preservation-bounded.json" -Raw | ConvertFrom-Json
    if (-not $manifest.preservation.verified -or -not $manifest.readerBoundaryGate.passed -or -not $manifest.unchangedSizeMtime) { throw 'Preservation gates incomplete.' }
    if (-not (Test-Path -LiteralPath 'F:\Strata-data\lean-qwenflash-audit' -PathType Container)) { throw 'Protected source missing.' }
    $hash = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash
    if ($hash -ne '207A4A3703052B98BEB75760D776B54876A3DBDBAA689434D9CB3AE493FD9DA1' -or (Get-Item -LiteralPath $archive).Length -ne 181567568) { throw 'Preservation archive mismatch.' }
    $distros = Get-Distros
    $lean = @($distros | Where-Object name -eq 'Lean-AMD')
    if ($lean.Count -ne 1 -or $lean[0].key -ne '{780b2058-a1fd-46fd-b036-eafbd31c5f1f}' -or $lean[0].base -ne 'F:\Lean-AMD\wsl') { throw 'Registration identity mismatch.' }
    $list = Get-WslList
    if ($list -notmatch '(?m)^\s*Lean-AMD\s+Stopped\s+2\s*$') { throw 'Lean-AMD is not verified stopped.' }
    $refs = @(Get-CimInstance Win32_Process | Where-Object {
        $_.ProcessId -ne $PID -and $_.CommandLine -match '(?i)Lean-AMD[\\/]wsl|--distribution\s+Lean-AMD|(?:^|\s)-d\s+Lean-AMD(?:\s|$)'
    } | Select-Object ProcessId,Name,CommandLine)
    if ($refs.Count) { throw 'Active process reference to target.' }
    $handle = [IO.File]::Open($target,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::None)
    $handle.Dispose()
    $receipt.before = @{bytes=$before.Length; mtime=$before.LastWriteTimeUtc.ToString('o'); distributions=$distros; list=$list; archiveSHA256=$hash; exclusiveRead='passed'; processReferences=$refs; free=@(Get-PSDrive C,F | Select-Object Name,Free)}
    $receipt.status = 'preflight-passed'
    $receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath -Encoding utf8
    $result = (& wsl.exe --unregister Lean-AMD 2>&1 | Out-String) -replace "`0", ''
    $exit = $LASTEXITCODE
    $receipt.commandResult = @{exitCode=$exit; output=$result}
    if ($exit -ne 0) { throw 'Unregister failed; no alternate deletion permitted.' }
    $after = Get-Distros
    if (@($after | Where-Object name -eq 'Lean-AMD').Count -or (Test-Path -LiteralPath $target)) { throw 'Unregister did not fully retire target.' }
    foreach ($other in @($distros | Where-Object name -ne 'Lean-AMD')) {
        if (@($after | Where-Object { $_.key -eq $other.key -and $_.base -eq $other.base -and $_.name -eq $other.name }).Count -ne 1) { throw 'Other distribution identity changed.' }
    }
    $listAfter = Get-WslList
    if ($list -match '(?m)^\s*\*?\s*Ubuntu\s+Running' -and $listAfter -notmatch '(?m)^\s*\*?\s*Ubuntu\s+Running') { throw 'Ubuntu running state unexpectedly changed.' }
    $receipt.removedBytes = $before.Length
    $receipt.after = @{distributions=$after; list=$listAfter; targetAbsent=$true; archiveSurvives=(Test-Path -LiteralPath $archive); sourceSurvives=(Test-Path -LiteralPath 'F:\Strata-data\lean-qwenflash-audit'); free=@(Get-PSDrive C,F | Select-Object Name,Free)}
    $receipt.status = 'passed'
} catch {
    $receipt.status = 'failed-retained-for-reconciliation'
    $receipt.error = $_.Exception.Message
    throw
} finally {
    $receipt.completedUtc = [DateTime]::UtcNow.ToString('o')
    $receipt | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $receiptPath -Encoding utf8
}
$receipt | ConvertTo-Json -Depth 8
