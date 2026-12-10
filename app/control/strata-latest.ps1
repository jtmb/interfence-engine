param([ValidateSet('Start','Status','Unload','Stop','Serve')][string]$Action='Start',[string]$Model)
$ErrorActionPreference='Stop'
$strataRoot='D:\Codex\strata'
$strataControl=Join-Path $strataRoot 'candidate-0.1.75.2\control'
$strataConfigPath=Join-Path $strataRoot 'strata-coder-uncensored-latest.json'
$strataRuntime=Join-Path $strataRoot 'runtime'
$strataOwnerPath=Join-Path $strataRuntime 'owner.json'
$strataConfig=Get-Content -LiteralPath $strataConfigPath -Raw | ConvertFrom-Json
$strataCatalogPath=Join-Path $strataRoot 'models.json'
$strataCatalog=if(Test-Path -LiteralPath $strataCatalogPath){Get-Content -LiteralPath $strataCatalogPath -Raw|ConvertFrom-Json}else{$null}
if($Action -eq 'Start' -and -not $Model -and $strataCatalog) {$Model=$strataCatalog.default_model}
if($Model -and (-not $strataCatalog -or $Model -notin @($strataCatalog.models.PSObject.Properties.Name))) {throw 'Requested model is not in the reviewed catalog.'}
$strataBase='http://{0}:{1}' -f $strataConfig.host,$strataConfig.port

function Read-StrataHealth {
    try { Invoke-RestMethod -Uri "$strataBase/health" -TimeoutSec 3 } catch { $null }
}
function Assert-StrataHealth($Value) {
    $strataAllowed=if($strataCatalog){@($strataCatalog.models.PSObject.Properties.Name)}else{@($strataConfig.model_name)}
    # An explicitly selected, reviewed benchmark can remain selected after unload.
    # Recognize its controller health without publishing it or allowing private
    # startup selections. Authentication/PID/busy/retirement checks remain below.
    if($Value.controller -eq 1 -and $strataCatalog -and $strataCatalog.benchmark_models) {
        $strataAllowed=@($strataAllowed)+@($strataCatalog.benchmark_models.PSObject.Properties.Name)
    }
    if(-not $Value -or $Value.service -ne 'strata' -or $Value.model -notin $strataAllowed -or
       -not $Value.api_key -or $Value.max_context -ne 131072) { throw 'The endpoint is not the expected protected Strata model.' }
}
function Read-StrataHeaders {
    Add-Type -AssemblyName System.Security
    $strataKeyFile=Join-Path $env:LOCALAPPDATA 'Strata\uncensored-api-key.dpapi'
    $strataPlain=[Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($strataKeyFile),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
    $strataKey=[Text.Encoding]::UTF8.GetString($strataPlain)
    if(-not $strataKey) {throw 'The existing protected Strata key is empty.'}
    @{Authorization='Bearer '+$strataKey}
}
function Read-OwnedServer {
    if(-not(Test-Path -LiteralPath $strataOwnerPath)) {throw 'No latest-Strata ownership receipt; no process will be stopped.'}
    $strataOwner=Get-Content -LiteralPath $strataOwnerPath -Raw | ConvertFrom-Json
    $strataProcess=Get-CimInstance Win32_Process -Filter "ProcessId=$($strataOwner.pid)"
    if(-not $strataProcess) {return $null}
    $strataOwnedConfig=if($strataOwner.catalog){$strataCatalogPath}else{$strataConfigPath}
    if($strataProcess.ExecutablePath -ne (Join-Path $strataControl 'python\python.exe') -or
       $strataProcess.CommandLine -notlike "*$strataOwnedConfig*" -or
       ([DateTime]$strataProcess.CreationDate).ToUniversalTime().Ticks -ne ([DateTime]$strataOwner.startUtc).ToUniversalTime().Ticks) {
        throw 'The PID no longer identifies the owned latest-Strata server; preserved.'
    }
    $strataProcess
}

$strataHealth=Read-StrataHealth
if($Action -eq 'Status') {
    if($strataHealth) {Assert-StrataHealth $strataHealth;$strataHealth|ConvertTo-Json -Compress}
    else {Write-Output '{"status":"stopped","version":"0.1.75.2"}'}
    exit 0
}
$strataHeaders=Read-StrataHeaders
if($Action -in 'Unload','Stop') {
    if(-not $strataHealth) {
        if(Get-NetTCPConnection -LocalPort $strataConfig.port -State Listen -ErrorAction SilentlyContinue) {throw 'Port occupied; endpoint ownership unverified.'}
        Write-Host 'Strata is not running.';exit 0
    }
    Assert-StrataHealth $strataHealth
    $strataOwned=Read-OwnedServer
    if(-not $strataOwned) {throw 'Endpoint exists without the recorded owned process; preserved.'}
    $strataStatus=Invoke-RestMethod -Uri "$strataBase/v1/status" -Headers $strataHeaders -TimeoutSec 5
    if($strataStatus.activity.in_flight -ne 0) {throw 'Strata is working; finish or cancel its request before unloading.'}
    if($strataHealth.loaded) {
        $strataUnloaded=Invoke-RestMethod -Uri "$strataBase/v1/unload" -Method Post -Headers $strataHeaders -ContentType 'application/json' -Body '{}' -TimeoutSec 120
        if($strataUnloaded.status -ne 'unloaded' -or $strataUnloaded.loaded) {throw 'Unload was not confirmed; server preserved.'}
    }
    if($Action -eq 'Stop' -and $strataHealth.controller -eq 1){
        $strataRetired=Invoke-RestMethod -Uri "$strataBase/v1/retire" -Method Post -Headers $strataHeaders -ContentType 'application/json' -Body '{}' -TimeoutSec 600
        if(-not $strataRetired.retired -or $strataRetired.loaded){throw 'Controller retirement was not confirmed; preserved.'}
    }
    $strataChildren=@(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($strataOwned.ProcessId)")
    $strataUnexpected=@($strataChildren|Where-Object {
        -not (($_.Name -eq 'conhost.exe' -and $_.ExecutablePath -eq (Join-Path $env:SystemRoot 'System32\conhost.exe')) -or
        ($strataHealth.controller -eq 1 -and $_.ExecutablePath -eq (Join-Path $strataControl 'python\python.exe') -and $_.CommandLine -like '*native_backend.py*')) })
    if($strataUnexpected.Count -ne 0) {throw 'Engine/helper descendants remain after unload; supervisor preserved.'}
    if($Action -eq 'Stop') {
        if($strataHealth.controller -eq 1){
            $strataEngineDescendants=@(Get-CimInstance Win32_Process | Where-Object {$_.Name -in 'strata.exe','strata-vision.exe','strata-vision-hip.exe'})
            if($strataEngineDescendants.Count){throw 'Engine descendants remain; controller preserved.'}
        }
        $strataOwned=Read-OwnedServer
        if($strataOwned) {Stop-Process -Id $strataOwned.ProcessId;Wait-Process -Id $strataOwned.ProcessId -Timeout 15 -ErrorAction SilentlyContinue}
        $strataConsoleDeadline=[DateTime]::UtcNow.AddSeconds(10)
        do {
            $strataConsoleRemaining=@($strataChildren|Where-Object {Get-Process -Id $_.ProcessId -ErrorAction SilentlyContinue})
            if($strataConsoleRemaining.Count -ne 0) {Start-Sleep -Milliseconds 250}
        } while($strataConsoleRemaining.Count -ne 0 -and [DateTime]::UtcNow -lt $strataConsoleDeadline)
        if($strataConsoleRemaining.Count -ne 0) {throw 'The owned console host did not exit with the supervisor; preserved for inspection.'}
        Write-Host 'Latest Strata stopped.'
    } else {Write-Host 'Strata unloaded; the next request loads it.'}
    exit 0
}

function Start-StrataControllerIfOff {
    $launchMutex=[Threading.Mutex]::new($false,'Local\StrataControllerLaunch8082')
    $launchAcquired=$false
    try {
        try { $launchAcquired=$launchMutex.WaitOne([TimeSpan]::FromSeconds(75)) }
        catch [Threading.AbandonedMutexException] { $launchAcquired=$true }
        if(-not $launchAcquired) { throw 'Timed out waiting for another controller launch.' }
        $runningHealth=Read-StrataHealth
        if($runningHealth) { return $runningHealth }
    if(Get-NetTCPConnection -LocalPort $strataConfig.port -State Listen -ErrorAction SilentlyContinue) {throw 'The Strata port is occupied; no other service will be stopped.'}
    if(Get-CimInstance Win32_Process -Filter "Name='strata.exe'") {throw 'Another Strata model is loaded. Unload it before starting this one.'}
    New-Item -ItemType Directory -Force -Path $strataRuntime | Out-Null
    $strataProcessSettings=@{
        TEMP=(Join-Path $strataRoot 'state\tmp');TMP=(Join-Path $strataRoot 'state\tmp');TMPDIR=(Join-Path $strataRoot 'state\tmp');
        APPDATA=(Join-Path $strataRoot 'state\appdata');LOCALAPPDATA=(Join-Path $strataRoot 'state\localappdata');
        XDG_CACHE_HOME=(Join-Path $strataRoot 'state\cache');XDG_CONFIG_HOME=(Join-Path $strataRoot 'state\config');
        XDG_DATA_HOME=(Join-Path $strataRoot 'state\data');XDG_STATE_HOME=(Join-Path $strataRoot 'state\state');
        PYTHONPATH=$strataControl;PYTHONDONTWRITEBYTECODE='1';PYTHONNOUSERSITE='1';PYTHONUTF8='1';
        STRATA_API_KEY=$strataHeaders.Authorization.Substring(7)
    }
    $strataPrior=@{}
    try {
        foreach($strataName in $strataProcessSettings.Keys) {
            if($strataName -in 'TEMP','TMP','TMPDIR','APPDATA','LOCALAPPDATA','XDG_CACHE_HOME','XDG_CONFIG_HOME','XDG_DATA_HOME','XDG_STATE_HOME') {
                New-Item -ItemType Directory -Force -Path $strataProcessSettings[$strataName]|Out-Null
            }
            $strataPrior[$strataName]=[Environment]::GetEnvironmentVariable($strataName,'Process')
            [Environment]::SetEnvironmentVariable($strataName,$strataProcessSettings[$strataName],'Process')
        }
        $strataLaunchArgs=@('-B',(Join-Path $PSScriptRoot 'start_runtime.py'))
        if($Model){$strataLaunchArgs+=@('--initial-model',$Model)}
        $strataLaunchJson=& (Join-Path $strataControl 'python\python.exe') @strataLaunchArgs
        if($LASTEXITCODE -ne 0) {throw 'Latest Strata background launch failed.'}
        $strataLaunch=$strataLaunchJson|ConvertFrom-Json
        $strataStarted=Get-Process -Id $strataLaunch.pid
    } finally {
        foreach($strataName in $strataPrior.Keys) {[Environment]::SetEnvironmentVariable($strataName,$strataPrior[$strataName],'Process')}
    }
    $strataActual=Get-CimInstance Win32_Process -Filter "ProcessId=$($strataStarted.Id)"
    @{pid=$strataStarted.Id;startUtc=([DateTime]$strataActual.CreationDate).ToUniversalTime().ToString('o');catalog=$strataCatalogPath;config=$strataConfigPath;version='0.1.75.2';consumer='User Strata coding service';endCondition='Stop/unload through strata-latest.ps1; runtime package retained while used'}|ConvertTo-Json|Set-Content -LiteralPath $strataOwnerPath -Encoding UTF8
    $strataDeadline=[DateTime]::UtcNow.AddSeconds(60)
    do {Start-Sleep -Milliseconds 500;$strataHealth=Read-StrataHealth} while(-not $strataHealth -and [DateTime]::UtcNow -lt $strataDeadline -and -not $strataStarted.HasExited)
        return $strataHealth
    } finally {
        if($launchAcquired) { $launchMutex.ReleaseMutex() }
        $launchMutex.Dispose()
    }
}
if(-not $strataHealth) { $strataHealth=Start-StrataControllerIfOff }
Assert-StrataHealth $strataHealth
if(-not (Read-OwnedServer)) { throw 'Endpoint exists without the recorded owned process; preserved.' }
if($Action -eq 'Serve') {$strataHealth|ConvertTo-Json -Compress;exit 0}
if(-not $strataHealth.controller) {throw 'The previous single-model server is still running; migrate only when OpenCode and Strata are idle.'}
if(-not $strataHealth.loaded -or ($Model -and $strataHealth.model -ne $Model)) {
    Write-Host 'Loading Strata 0.1.75.2...'
    $strataLoadBody=if($Model){@{model=$Model}|ConvertTo-Json -Compress}else{'{}'}
    Invoke-RestMethod -Uri "$strataBase/v1/load" -Method Post -Headers $strataHeaders -ContentType 'application/json' -Body $strataLoadBody -TimeoutSec 600 | Out-Null
}
$strataHealth=Read-StrataHealth;Assert-StrataHealth $strataHealth
if(-not $strataHealth.loaded) {throw "The model did not load; inspect $strataRuntime logs."}
Write-Host "Strata 0.1.75.2 ready: $strataBase"
$strataHealth|ConvertTo-Json -Compress
