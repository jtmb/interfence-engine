param([ValidatePattern('^[a-z0-9-]+$')][string]$ReceiptName='strata-installed-lifecycle-final')
$ErrorActionPreference='Stop'
$strataLauncher='F:\Lean-AMD\strata\strata-latest.ps1'
$strataReceipt="F:\Lean-AMD\evidence\$ReceiptName.json"
if(Test-Path -LiteralPath $strataReceipt) {throw 'Refuse overwriting unique lifecycle evidence'}
$strataResult=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');status='running'}
try {
    $strataBefore=Get-Content -LiteralPath 'F:\Lean-AMD\strata\runtime\owner.json' -Raw | ConvertFrom-Json
    $strataResult.beforePID=$strataBefore.pid
    $strataResult.beforeModelProcesses=@(Get-CimInstance Win32_Process -Filter "Name='strata.exe'" | Where-Object ParentProcessId -eq $strataBefore.pid | Select-Object ProcessId,ParentProcessId,CreationDate,ExecutablePath)
    $strataResult.stopOutput=@(& $strataLauncher -Action Stop 6>&1 | ForEach-Object ToString)
    $strataResult.oldSupervisorExited=-not [bool](Get-CimInstance Win32_Process -Filter "ProcessId=$($strataBefore.pid)")
    $strataResult.modelProcessesAfterStop=@(Get-CimInstance Win32_Process -Filter "Name='strata.exe'" | Select-Object ProcessId,ExecutablePath)
    if(-not $strataResult.oldSupervisorExited -or $strataResult.modelProcessesAfterStop.Count -ne 0) {throw 'Installed stop left owned processes'}
    $strataResult.startViaExistingBatch=@(& cmd.exe /c 'C:\Users\james\Strata\run-coder-uncensored.bat')
    if($LASTEXITCODE -ne 0) {throw 'Existing batch start failed'}
    $strataAfter=Get-Content -LiteralPath 'F:\Lean-AMD\strata\runtime\owner.json' -Raw | ConvertFrom-Json
    $strataResult.afterPID=$strataAfter.pid
    $strataResult.afterModelProcesses=@(Get-CimInstance Win32_Process -Filter "Name='strata.exe'" | Where-Object ParentProcessId -eq $strataAfter.pid | Select-Object ProcessId,ParentProcessId,CreationDate,ExecutablePath)
    $strataResult.restartNewPID=$strataBefore.pid -ne $strataAfter.pid
    $strataConfig=Get-Content -LiteralPath 'F:\Lean-AMD\strata\strata-coder-uncensored-latest.json' -Raw | ConvertFrom-Json
    $strataBase='http://{0}:{1}' -f $strataConfig.host,$strataConfig.port
    Add-Type -AssemblyName System.Security
    $strataKeyFile=Join-Path $env:LOCALAPPDATA 'Strata\uncensored-api-key.dpapi'
    $strataPlain=[Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($strataKeyFile),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
    $strataHeaders=@{Authorization='Bearer '+[Text.Encoding]::UTF8.GetString($strataPlain)}
    $strataResult.health=Invoke-RestMethod -Uri "$strataBase/health" -TimeoutSec 5
    $strataStatus=Invoke-RestMethod -Uri "$strataBase/v1/status" -Headers $strataHeaders -TimeoutSec 5
    $strataResult.engineInfo=$strataStatus.engine
    $strataBody=@{model='strata';messages=@(@{role='user';content='Return only the integer result of 17*19.'});max_tokens=32;reasoning_effort='none';temperature=0}|ConvertTo-Json -Depth 4 -Compress
    $strataAnswer=Invoke-RestMethod -Uri "$strataBase/v1/chat/completions" -Headers $strataHeaders -ContentType 'application/json' -Body $strataBody -Method Post -TimeoutSec 180
    $strataResult.restartAnswer=$strataAnswer.choices[0].message.content
    $strataResult.restartAnswerCorrect=$strataResult.restartAnswer.Trim() -eq '323'
    $strataResult.unloadThroughExistingTool=@(& 'C:\Users\james\Strata\unload-strata-models.ps1' -Model uncensored 6>&1 | ForEach-Object ToString)
    $strataResult.healthAfterUnload=Invoke-RestMethod -Uri "$strataBase/health" -TimeoutSec 5
    $strataResult.consoleHostsOfLiveSupervisor=@(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($strataAfter.pid)" | Where-Object Name -eq 'conhost.exe' | Select-Object ProcessId,Name,ExecutablePath)
    $strataResult.engineChildrenAfterUnload=@(Get-CimInstance Win32_Process -Filter "ParentProcessId=$($strataAfter.pid)" | Where-Object Name -ne 'conhost.exe' | Select-Object ProcessId,Name,ExecutablePath)
    if(-not $strataResult.restartAnswerCorrect -or $strataResult.healthAfterUnload.loaded -or $strataResult.engineChildrenAfterUnload.Count -ne 0) {throw 'Installed lifecycle evidence failed'}
    $strataResult.status='passed'
} catch {
    $strataResult.status='failed';$strataResult.error=$_.Exception.Message;throw
} finally {
    $strataResult|ConvertTo-Json -Depth 9|Set-Content -LiteralPath $strataReceipt -Encoding UTF8
}
[pscustomobject]$strataResult|Select-Object status,beforePID,afterPID,restartNewPID,restartAnswerCorrect,healthAfterUnload,engineChildrenAfterUnload|ConvertTo-Json -Depth 4
