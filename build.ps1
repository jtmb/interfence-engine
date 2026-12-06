param(
    [string]$InstallRoot = (Join-Path $PSScriptRoot 'app'),
    [string]$TargetDir = $(if ($env:CARGO_TARGET_DIR) { $env:CARGO_TARGET_DIR } else { Join-Path ([IO.Path]::GetTempPath()) 'interfence-engine-target' }),
    [int]$Jobs = 2,
    [switch]$InstallRust
)
# Portable release build for the native Windows app.
# Everything is resolved from this script's own location, the user's temp or data
# directory, or a documented environment variable. No machine-specific path is baked in.
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repo = $PSScriptRoot
$source = Join-Path $repo 'scripts/runtime/interfence-engine'
$manifest = Join-Path $source 'Cargo.toml'
if (-not (Test-Path $manifest)) { throw "Cargo manifest not found: $manifest" }

function Resolve-Cargo {
    $candidates = @()
    if ($env:CARGO_HOME) { $candidates += (Join-Path $env:CARGO_HOME 'bin\cargo.exe') }
    $candidates += (Join-Path $env:USERPROFILE '.cargo\bin\cargo.exe')
    if ($env:LOCALAPPDATA) { $candidates += (Join-Path $env:LOCALAPPDATA 'interfence-engine\rustup\cargo\bin\cargo.exe') }
    $onPath = Get-Command cargo -ErrorAction SilentlyContinue
    if ($onPath) { $candidates = @($onPath.Source) + $candidates }
    foreach ($candidate in $candidates) {
        if ($candidate -and (Test-Path -LiteralPath $candidate)) { return $candidate }
    }
    return $null
}

function Install-MinimalRust {
    $root = Join-Path $env:LOCALAPPDATA 'interfence-engine'
    $cargoHome = Join-Path $root 'cargo'
    $rustupHome = Join-Path $root 'rustup'
    New-Item -ItemType Directory -Force -Path $root | Out-Null
    $installer = Join-Path $root 'rustup-init.exe'
    $url = 'https://static.rust-lang.org/rustup/dist/x86_64-pc-windows-msvc/rustup-init.exe'
    if (-not (Test-Path -LiteralPath $installer)) {
        Invoke-WebRequest -UseBasicParsing $url -OutFile $installer
    }
    $hashContent = (Invoke-WebRequest -UseBasicParsing ($url + '.sha256')).Content
    if ($hashContent -is [byte[]]) { $hashContent = [Text.Encoding]::ASCII.GetString($hashContent) }
    $expected = ($hashContent.Trim() -split '\s+')[0]
    if ((Get-FileHash $installer -Algorithm SHA256).Hash.ToLowerInvariant() -ne $expected) {
        throw 'Rust installer SHA256 mismatch; installer preserved, nothing installed.'
    }
    $previousCargoHome = $env:CARGO_HOME
    $previousRustupHome = $env:RUSTUP_HOME
    try {
        $env:CARGO_HOME = $cargoHome
        $env:RUSTUP_HOME = $rustupHome
        & $installer -y --no-modify-path --profile minimal --default-toolchain stable
        if ($LASTEXITCODE -ne 0) { throw 'Rust installation failed.' }
    }
    finally {
        $env:CARGO_HOME = $previousCargoHome
        $env:RUSTUP_HOME = $previousRustupHome
    }
    $env:CARGO_HOME = $cargoHome
    $env:RUSTUP_HOME = $rustupHome
    return (Join-Path $cargoHome 'bin\cargo.exe')
}

$cargo = Resolve-Cargo
if (-not $cargo) {
    if (-not $InstallRust) {
        throw 'Rust toolchain not found. Install Rust (https://rustup.rs) or rerun with -InstallRust for a minimal toolchain under %LOCALAPPDATA%\interfence-engine.'
    }
    $cargo = Install-MinimalRust
}

# Rust on Windows links with the MSVC toolchain; surface a clear message instead of a linker dump.
$vsWhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (Test-Path -LiteralPath $vsWhere) {
    $vcTools = & $vsWhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (-not $vcTools) {
        throw 'Visual Studio C++ build tools (MSVC x64) not found. Install "Desktop development with C++" or build from a Developer PowerShell.'
    }
}

New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
New-Item -ItemType Directory -Force -Path $InstallRoot | Out-Null

$env:CARGO_TARGET_DIR = $TargetDir
$env:PATH = (Split-Path -Parent $cargo) + ';' + $env:PATH

& $cargo build --release --locked --manifest-path $manifest -j $Jobs
if ($LASTEXITCODE -ne 0) { throw 'Rust build failed.' }

# Package the existing guarded launcher; never a second server implementation.
$control = Join-Path $InstallRoot 'control'
New-Item -ItemType Directory -Force -Path $control | Out-Null
Copy-Item (Join-Path $repo 'scripts\runtime\strata-latest.ps1') (Join-Path $control 'strata-latest.ps1') -Force
Copy-Item (Join-Path $repo 'scripts\runtime\start_runtime.py') (Join-Path $control 'start_runtime.py') -Force
Copy-Item (Join-Path $repo 'scripts\runtime\backend_updates.py') (Join-Path $control 'backend_updates.py') -Force

$icon = Get-ChildItem (Join-Path $TargetDir 'release\build\interfence-engine-*\out\interfence-engine.ico') -ErrorAction SilentlyContinue |
    Sort-Object LastWriteTimeUtc -Descending | Select-Object -First 1
if (-not $icon) { throw 'Generated app icon is missing; package not replaced.' }
Copy-Item -LiteralPath $icon.FullName (Join-Path $InstallRoot 'interfence-engine.ico') -Force

$assets = Join-Path $InstallRoot 'assets'
New-Item -ItemType Directory -Force -Path $assets | Out-Null
Copy-Item -LiteralPath (Join-Path $source 'assets\logo.svg') (Join-Path $assets 'logo.svg') -Force
Copy-Item -LiteralPath (Join-Path $source 'README.md') (Join-Path $InstallRoot 'README.md') -Force
Copy-Item -LiteralPath (Join-Path $TargetDir 'release\interfence-engine.exe') (Join-Path $InstallRoot 'interfence-engine.exe') -Force

$exe = Join-Path $InstallRoot 'interfence-engine.exe'
Write-Output $exe
Write-Output ('SHA256 ' + (Get-FileHash $exe -Algorithm SHA256).Hash)
