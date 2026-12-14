# Read-only memory attribution sampler for IHM screening runs.
# Logs once per second until the named process exits (or MaxSeconds): available RAM, the
# process's GPU dedicated/shared usage (WDDM), system file cache and modified page list.
param(
    [Parameter(Mandatory)] [string]$ProcessName,
    [Parameter(Mandatory)] [string]$Output,
    [int]$MaxSeconds = 3600,
    [int]$WaitStartSeconds = 120
)
$ErrorActionPreference = 'SilentlyContinue'
$deadline = (Get-Date).AddSeconds($WaitStartSeconds)
$proc = $null
while (-not $proc -and (Get-Date) -lt $deadline) { $proc = Get-Process $ProcessName -ErrorAction SilentlyContinue | Select-Object -First 1; if (-not $proc) { Start-Sleep -Milliseconds 500 } }
if (-not $proc) { "process $ProcessName not found" | Set-Content $Output; exit 1 }
$id = $proc.Id
"t,available_mib,cache_mib,modified_mib,gpu_dedicated_mib,gpu_shared_mib,ws_mib" | Set-Content $Output
$start = Get-Date
while (-not $proc.HasExited -and ((Get-Date) - $start).TotalSeconds -lt $MaxSeconds) {
    $s = (Get-Counter -Counter @('\Memory\Available MBytes', '\Memory\Cache Bytes', '\Memory\Modified Page List Bytes',
        "\GPU Process Memory(pid_$($id)_*)\Dedicated Usage", "\GPU Process Memory(pid_$($id)_*)\Shared Usage")).CounterSamples
    $get = { param($pattern) ($s | Where-Object Path -like $pattern | Measure-Object CookedValue -Sum).Sum }
    $proc.Refresh()
    '{0:N1},{1},{2},{3},{4},{5},{6}' -f ((Get-Date) - $start).TotalSeconds, [int](& $get '*available mbytes'),
        [int]((& $get '*\cache bytes') / 1MB), [int]((& $get '*modified page list bytes') / 1MB),
        [int]((& $get '*dedicated usage') / 1MB), [int]((& $get '*shared usage') / 1MB), [int]($proc.WorkingSet64 / 1MB) |
        Add-Content $Output
    Start-Sleep -Milliseconds 700
}
