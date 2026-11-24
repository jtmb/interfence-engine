param(
    [string]$InstallRoot = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) 'app'),
    [string]$TargetDir,
    [int]$Jobs = 2,
    [switch]$InstallRust,
    [string]$SourceRoot
)
# Compatibility entry point. The canonical, portable builder lives at the
# repository root (build.ps1) and packages into app/ without machine-specific
# paths. This shim keeps the historical call site working.
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$build = Join-Path $repo 'build.ps1'
$arguments = @{ InstallRoot = $InstallRoot; Jobs = $Jobs }
if ($TargetDir) { $arguments.TargetDir = $TargetDir }
if ($InstallRust) { $arguments.InstallRust = $true }
& $build @arguments
