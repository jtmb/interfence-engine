param([string]$Project)
$ErrorActionPreference='Stop'
if(-not $Project) {$Project=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..\..'))}
$strataProject=(Resolve-Path -LiteralPath $Project).ProviderPath
if(-not(Get-Item -LiteralPath $strataProject).PSIsContainer) {throw 'Choose a project directory'}
$global:LASTEXITCODE=0
& (Join-Path $PSScriptRoot 'strata-latest.ps1') -Action Serve
if($LASTEXITCODE -ne 0) {throw 'Local controller did not start'}
$strataLinuxProject=(& wsl.exe -d kali-linux -u root --exec wslpath -u $strataProject | Out-String).Trim()
if($LASTEXITCODE -ne 0 -or -not $strataLinuxProject.StartsWith('/')) {throw 'Kali project-path conversion failed'}
$strataTerminal=Get-Command wt.exe -ErrorAction SilentlyContinue
if($strataTerminal) {
    # This is the interactive window explicitly requested by the user.
    $strataArgs=@('-w','new','new-tab','--title','"Hey Dummy - Kali"','wsl.exe','-d','kali-linux','-u','root',
                  '--cd',('"'+$strataLinuxProject+'"'),'--','/root/.opencode/bin/opencode')
    Start-Process -FilePath $strataTerminal.Source -ArgumentList $strataArgs | Out-Null
} else {
    & wsl.exe -d kali-linux -u root --cd $strataLinuxProject -- /root/.opencode/bin/opencode
}
