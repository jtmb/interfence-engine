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
    if ($env:LOCALAPPDATA) {
        $candidates += (Join-Path $env:LOCALAPPDATA 'interfence-engine\cargo\bin\cargo.exe')
        $candidates += (Join-Path $env:LOCALAPPDATA 'interfence-engine\rustup\cargo\bin\cargo.exe')
    }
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
    Assert-RealAncestors -Path $root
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
        & $installer -y --no-modify-path --profile minimal --default-toolchain stable | Out-Null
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

# Reject reparse points (junctions, symlinks) from the volume root down to the
# directories we create or write: a junction could redirect the build, the
# optional toolchain bootstrap, or the packaged outputs outside the intended tree.
function Assert-RealAncestors {
    param([Parameter(Mandatory = $true)][string]$Path)
    $full = [IO.Path]::GetFullPath($Path)
    $volume = [IO.Path]::GetPathRoot($full)
    if (-not $volume) { throw "Cannot determine the volume root for: $full" }
    $rootItem = Get-Item -LiteralPath $volume -Force
    if (($rootItem.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Refusing path whose volume root is a reparse point: $volume"
    }
    $current = $volume
    foreach ($part in @($full.Substring($volume.Length) -split '[\\/]' | Where-Object { $_ -ne '' })) {
        $current = Join-Path $current $part
        $item = Get-Item -LiteralPath $current -Force -ErrorAction SilentlyContinue
        if (-not $item) { return }
        if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
            throw "Refusing path that traverses a reparse point: $current"
        }
        if (-not $item.PSIsContainer) { throw "Refusing path with a non-directory component: $current" }
    }
}

# Validate every path this script may create or write before the optional
# toolchain bootstrap can create its app-local root.
Assert-RealAncestors -Path $TargetDir
Assert-RealAncestors -Path $InstallRoot

$cargo = Resolve-Cargo
if (-not $cargo) {
    if (-not $InstallRust) {
        throw 'Rust toolchain not found. Install Rust (https://rustup.rs) or rerun with -InstallRust for a minimal toolchain under %LOCALAPPDATA%\interfence-engine.'
    }
    $cargo = Install-MinimalRust
}

# The minimal install lives outside rustup's default locations, so a later run
# (without -InstallRust) must still be pointed at it or cargo finds no toolchain.
if (-not $env:RUSTUP_HOME -and $env:LOCALAPPDATA) {
    $localRustup = Join-Path $env:LOCALAPPDATA 'interfence-engine\rustup'
    if (Test-Path -LiteralPath (Join-Path $localRustup 'toolchains')) {
        $env:RUSTUP_HOME = $localRustup
        if (-not $env:CARGO_HOME) { $env:CARGO_HOME = Join-Path $env:LOCALAPPDATA 'interfence-engine\cargo' }
    }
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

# Resolve exactly one generated icon before any packaged output is replaced.
# Two layouts are supported, both anchored on this package's own name:
#   legacy:  <target>\release\build\interfence-engine-<hash>\out\interfence-engine.ico
#   current: <target>\release\build\interfence-engine\<hash>\out\interfence-engine.ico  (observed with Cargo 1.100.1)
# Every ancestor is verified to be a real directory, never a junction or other
# reparse point, before it is enumerated or read. Anything else is ignored, and
# competing icons fail closed rather than selecting a stale candidate by
# timestamp.
function Assert-RealDirectory {
    param([Parameter(Mandatory = $true)][string]$Path)
    $item = Get-Item -LiteralPath $Path -Force
    if (-not $item.PSIsContainer) { throw "Generated app icon path is not a directory: $Path" }
    if (($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -ne 0) {
        throw "Generated app icon path traverses a reparse point: $Path"
    }
}

function Resolve-BuildIcon {
    param([Parameter(Mandatory = $true)][string]$TargetDir)

    $targetRoot = [IO.Path]::GetFullPath($TargetDir)
    if (-not (Test-Path -LiteralPath $targetRoot -PathType Container)) {
        throw "Generated app icon is missing: target directory not found: $targetRoot"
    }
    Assert-RealDirectory $targetRoot
    $releaseRoot = Join-Path $targetRoot 'release'
    if (-not (Test-Path -LiteralPath $releaseRoot -PathType Container)) {
        throw "Generated app icon is missing under $targetRoot; package not replaced."
    }
    Assert-RealDirectory $releaseRoot
    $buildRoot = Join-Path $releaseRoot 'build'
    if (-not (Test-Path -LiteralPath $buildRoot -PathType Container)) {
        throw "Generated app icon is missing under $targetRoot; package not replaced."
    }
    Assert-RealDirectory $buildRoot
    $containmentPrefix = $buildRoot.TrimEnd('\') + '\'
    $candidates = New-Object System.Collections.Generic.List[string]

    $nestedRoot = Join-Path $buildRoot 'interfence-engine'
    if (Test-Path -LiteralPath $nestedRoot -PathType Container) {
        Assert-RealDirectory $nestedRoot
        foreach ($dir in @(Get-ChildItem -LiteralPath $nestedRoot -Directory -Force -ErrorAction SilentlyContinue)) {
            if ($dir.Name -notmatch '^[0-9a-f]+$') { continue }
            Assert-RealDirectory $dir.FullName
            $out = Join-Path $dir.FullName 'out'
            if (Test-Path -LiteralPath $out -PathType Container) {
                Assert-RealDirectory $out
                $icon = Join-Path $out 'interfence-engine.ico'
                if (Test-Path -LiteralPath $icon -PathType Leaf) { $candidates.Add($icon) }
            }
        }
    }

    foreach ($dir in @(Get-ChildItem -LiteralPath $buildRoot -Directory -Force -ErrorAction SilentlyContinue)) {
        if ($dir.Name -notmatch '^interfence-engine-[0-9a-f]+$') { continue }
        Assert-RealDirectory $dir.FullName
        $out = Join-Path $dir.FullName 'out'
        if (Test-Path -LiteralPath $out -PathType Container) {
            Assert-RealDirectory $out
            $icon = Join-Path $out 'interfence-engine.ico'
            if (Test-Path -LiteralPath $icon -PathType Leaf) { $candidates.Add($icon) }
        }
    }

    $unique = @($candidates | Sort-Object -Unique)
    if ($unique.Count -eq 0) {
        throw "Generated app icon is missing under $buildRoot; package not replaced."
    }

    $hashes = @{}
    foreach ($candidate in $unique) {
        $full = [IO.Path]::GetFullPath($candidate)
        if (-not $full.StartsWith($containmentPrefix, [StringComparison]::OrdinalIgnoreCase)) {
            throw "Generated app icon escaped the build directory: $full"
        }
        $item = Get-Item -LiteralPath $full -Force
        if ($item.Attributes -band [IO.FileAttributes]::ReparsePoint) {
            throw "Generated app icon is a reparse point: $full"
        }
        $hashes[$full] = (Get-FileHash -LiteralPath $full -Algorithm SHA256).Hash
    }

    if ($unique.Count -eq 1) { return $unique[0] }

    $distinct = @($hashes.Values | Sort-Object -Unique)
    if ($distinct.Count -eq 1) {
        # Identical bytes in more than one layout: deterministic choice, never mtime.
        return (@($unique | Sort-Object))[0]
    }
    $detail = ($unique | ForEach-Object { "$_ [$($hashes[$_])]" }) -join '; '
    throw "Generated app icon is ambiguous; refusing to choose between: $detail"
}

$icon = Resolve-BuildIcon -TargetDir $TargetDir

# Package the existing guarded launcher; never a second server implementation.
$control = Join-Path $InstallRoot 'control'
Assert-RealAncestors -Path $control
New-Item -ItemType Directory -Force -Path $control | Out-Null
Copy-Item (Join-Path $repo 'scripts\runtime\strata-latest.ps1') (Join-Path $control 'strata-latest.ps1') -Force
Copy-Item (Join-Path $repo 'scripts\runtime\start_runtime.py') (Join-Path $control 'start_runtime.py') -Force
Copy-Item (Join-Path $repo 'scripts\runtime\backend_updates.py') (Join-Path $control 'backend_updates.py') -Force

Copy-Item -LiteralPath $icon (Join-Path $InstallRoot 'interfence-engine.ico') -Force

$assets = Join-Path $InstallRoot 'assets'
Assert-RealAncestors -Path $assets
New-Item -ItemType Directory -Force -Path $assets | Out-Null
Copy-Item -LiteralPath (Join-Path $source 'assets\logo.svg') (Join-Path $assets 'logo.svg') -Force
Copy-Item -LiteralPath (Join-Path $source 'README.md') (Join-Path $InstallRoot 'README.md') -Force
Copy-Item -LiteralPath (Join-Path $TargetDir 'release\interfence-engine.exe') (Join-Path $InstallRoot 'interfence-engine.exe') -Force

$exe = Join-Path $InstallRoot 'interfence-engine.exe'
Write-Output $exe
Write-Output ('SHA256 ' + (Get-FileHash $exe -Algorithm SHA256).Hash)
