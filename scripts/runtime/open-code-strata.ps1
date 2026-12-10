param([string]$Project)
$ErrorActionPreference='Stop'
if(-not $Project) {$Project=Read-Host 'Project folder'}
$strataProject=(Resolve-Path -LiteralPath $Project).Path
if(-not (Get-Item -LiteralPath $strataProject).PSIsContainer) {throw 'Choose a project folder.'}
& (Join-Path $PSScriptRoot 'strata-latest.ps1') -Action Start
$strataRoot='D:\Codex\strata'
$strataCfg=Get-Content -LiteralPath (Join-Path $strataRoot 'profiles\cybertiel35b-q4xl-mtp-cpuvision-u256-mtp3-t10-cache-adaptive-cold-mtp-v3.json') -Raw|ConvertFrom-Json
Add-Type -AssemblyName System.Security
$strataKeyFile=Join-Path $env:LOCALAPPDATA 'Strata\uncensored-api-key.dpapi'
$strataPlain=[Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($strataKeyFile),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
$strataKey=[Text.Encoding]::UTF8.GetString($strataPlain)
$strataProvider=@{
    providers=@{'strata-native'=@{
        name='Strata 0.1.52';package='@opencode/ai/providers/openai-compatible';
        settings=@{baseURL=('http://{0}:{1}/v1' -f $strataCfg.host,$strataCfg.port);apiKey=$strataKey;transport='http'};
        models=@{'cybertiel-35b'=@{
            modelID='cybertiel-35b-a3b-ud-q4_k_xl-mtp-llamacpp';name='CyberTiel 35B A3B';
            capabilities=@{tools=$true;input=@('text');output=@('text')};
            limit=@{context=131072;output=4096};compatibility=@{reasoningField='reasoning_content'};
            variants=@(@{id='fast';body=@{chat_template_kwargs=@{enable_thinking=$false}}},@{id='thinking-low';body=@{reasoning_effort='low';chat_template_kwargs=@{enable_thinking=$true}}})
        }}
    }};
    model=@{providerID='strata-native';model='cybertiel-35b';variant='fast'}
}
$strataProcessEnv=@{
    TEMP=(Join-Path $strataRoot 'state\tmp');TMP=(Join-Path $strataRoot 'state\tmp');TMPDIR=(Join-Path $strataRoot 'state\tmp');
    APPDATA=(Join-Path $strataRoot 'opencode-user\appdata');LOCALAPPDATA=(Join-Path $strataRoot 'opencode-user\localappdata');
    XDG_CONFIG_HOME=(Join-Path $strataRoot 'opencode-user\config');XDG_DATA_HOME=(Join-Path $strataRoot 'opencode-user\data');
    XDG_STATE_HOME=(Join-Path $strataRoot 'opencode-user\state');XDG_CACHE_HOME=(Join-Path $strataRoot 'opencode-user\cache');
    BUN_INSTALL_CACHE_DIR=(Join-Path $strataRoot 'opencode-user\cache\bun');NPM_CONFIG_CACHE=(Join-Path $strataRoot 'opencode-user\cache\npm');
    NPM_CONFIG_LOGS_DIR=(Join-Path $strataRoot 'opencode-user\cache\npm\logs');PYTHONDONTWRITEBYTECODE='1';
    PATH=((Join-Path $strataRoot 'candidate-0.1.52\control\python')+';'+$env:PATH);
    OPENCODE_CONFIG_CONTENT=($strataProvider|ConvertTo-Json -Depth 15 -Compress)
}
$strataPrior=@{}
Push-Location -LiteralPath $strataProject
try {
    foreach($strataName in $strataProcessEnv.Keys) {
        $strataPrior[$strataName]=[Environment]::GetEnvironmentVariable($strataName,'Process')
        if($strataName -notin 'PATH','PYTHONDONTWRITEBYTECODE','OPENCODE_CONFIG_CONTENT') {New-Item -ItemType Directory -Force -Path $strataProcessEnv[$strataName]|Out-Null}
        [Environment]::SetEnvironmentVariable($strataName,$strataProcessEnv[$strataName],'Process')
    }
    & 'C:\Users\james\AppData\Local\Programs\Veyra\0.3.0-preview.1\opencode.exe'
} finally {
    foreach($strataName in $strataPrior.Keys) {[Environment]::SetEnvironmentVariable($strataName,$strataPrior[$strataName],'Process')}
    Pop-Location
}
