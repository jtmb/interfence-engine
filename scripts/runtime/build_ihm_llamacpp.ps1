# Build pinned upstream llama.cpp with native sm_75 SASS for the IHM Qwen4 backend.
# The upstream Windows CUDA 12.4 release ships sm_75 as PTX only, so every kernel
# is JIT-compiled by the driver on first use (minutes, with large RAM spikes).
# Output: <InstallRoot>\llamacpp-<Tag>-cuda12.4-sm75 ; build tree under the artifact root.
param(
    [string]$Tag = 'b13171',
    [string]$Commit = '88405c1afe4557e6e90e078650d94d61a3a568aa',
    # where reviewed engine packages are installed, e.g. <your-drive>\Strata-data\install
    [string]$InstallRoot = $env:INTERFENCE_INSTALL_ROOT,
    [string]$CudaArch = '75-real',
    [int]$Jobs = 3
)
$ErrorActionPreference = 'Stop'
if ([string]::IsNullOrWhiteSpace($InstallRoot)) { throw 'Pass -InstallRoot or set INTERFENCE_INSTALL_ROOT' }

# git's stderr must not become a terminating error (Windows PowerShell 5.1); only the exit code decides
function Invoke-GitQuiet([string[]]$GitArgs) {
    $previous = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    try { & git @GitArgs 2>&1 | Out-Null; return $LASTEXITCODE } finally { $ErrorActionPreference = $previous }
}

$repo = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$artifacts = if ($env:INTERFENCE_ARTIFACT_ROOT) { $env:INTERFENCE_ARTIFACT_ROOT } else { Join-Path $repo 'artifacts' }
$work = Join-Path $artifacts "build-llamacpp-$Tag-sm75"
$src = Join-Path $work 'src'
$build = Join-Path $work 'build'
$target = Join-Path $InstallRoot "llamacpp-$Tag-cuda12.4-sm75"
if (Test-Path $target) { throw "install target exists: $target" }
New-Item -ItemType Directory -Force $work | Out-Null
if (-not (Test-Path $src)) {
    git clone --quiet --depth 1 --branch $Tag https://github.com/ggml-org/llama.cpp $src
}
$head = (git -C $src rev-parse HEAD).Trim()
if ($head -ne $Commit) { throw "source commit $head is not the pinned $Commit" }
# IHM patches: opt-in at runtime (environment variables), default behaviour unchanged
$patches = @(Get-ChildItem (Join-Path $PSScriptRoot 'patches') -Filter "llamacpp-$Tag-*.patch" -ErrorAction SilentlyContinue)
foreach ($patch in $patches) {
    if ((Invoke-GitQuiet @('-C', $src, 'apply', '--reverse', '--check', $patch.FullName)) -eq 0) { continue }  # already applied
    if ((Invoke-GitQuiet @('-C', $src, 'apply', '--check', $patch.FullName)) -ne 0) { throw "patch does not apply: $($patch.Name)" }
    if ((Invoke-GitQuiet @('-C', $src, 'apply', $patch.FullName)) -ne 0) { throw "patch failed: $($patch.Name)" }
}

$vs = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -products * -latest -property installationPath
$vcvars = Join-Path $vs 'VC\Auxiliary\Build\vcvars64.bat'
$cuda = Get-ChildItem "$env:ProgramFiles\NVIDIA GPU Computing Toolkit\CUDA" -Directory | Where-Object Name -eq 'v12.4' | Select-Object -First 1
if (-not $cuda) { throw 'CUDA 12.4 toolkit not found' }
# ggml-cuda includes nvml.h (the library is loaded at runtime from the driver); a minimal
# toolkit install lacks the header, so use NVIDIA's pinned cuda_nvml_dev redistributable.
$nvmlInc = Join-Path $cuda.FullName 'include\nvml.h'
$extraInclude = ''
if (-not (Test-Path $nvmlInc)) {
    $nvmlZip = Join-Path $work 'cuda_nvml_dev-windows-x86_64-12.4.127-archive.zip'
    $nvmlDir = Join-Path $work 'nvml'
    if (-not (Test-Path $nvmlDir)) {
        curl.exe -L -s -S -o $nvmlZip 'https://developer.download.nvidia.com/compute/cuda/redist/cuda_nvml_dev/windows-x86_64/cuda_nvml_dev-windows-x86_64-12.4.127-archive.zip'
        $h = (Get-FileHash $nvmlZip -Algorithm SHA256).Hash.ToLower()
        if ($h -ne '8240b666b0da2aebc58c861410c70f4d5ffe157e7071586314ba0d79200f7519') { throw "nvml redistributable hash mismatch: $h" }
        Expand-Archive $nvmlZip $nvmlDir
    }
    $inc = (Get-ChildItem $nvmlDir -Recurse -Filter nvml.h | Select-Object -First 1).DirectoryName
    if (-not $inc) { throw 'nvml.h not found in the redistributable' }
    $extraInclude = $inc
}
$configure = @(
    # pin MSVC: a MinGW cmake/gcc earlier on PATH would otherwise be chosen and cannot link CUDA
    "cmake -S `"$src`" -B `"$build`" -G Ninja -DCMAKE_BUILD_TYPE=Release -DCMAKE_C_COMPILER=cl -DCMAKE_CXX_COMPILER=cl",
    "-DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=$CudaArch -DGGML_CUDA_FORCE_MMQ=ON",
    "-DGGML_NATIVE=OFF -DGGML_AVX2=ON -DGGML_FMA=ON -DGGML_F16C=ON -DGGML_BMI2=ON",
    "-DLLAMA_CURL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DBUILD_SHARED_LIBS=ON",
    "-DCUDAToolkit_ROOT=`"$($cuda.FullName)`" -DCMAKE_CUDA_COMPILER=`"$($cuda.FullName)\bin\nvcc.exe`""
) -join ' '
# a batch file keeps the quoted paths intact; PowerShell 5.1 re-quotes a long cmd /c argument
$batch = Join-Path $work 'build.cmd'
@(
    '@echo off',
    "call `"$vcvars`" >nul || exit /b 1",
    "set `"PATH=$($cuda.FullName)\bin;%PATH%`"",
    $(if ($extraInclude) { "set `"INCLUDE=$extraInclude;%INCLUDE%`"" } else { 'rem toolkit has nvml.h' }),
    "$configure || exit /b 1",
    "cmake --build `"$build`" --config Release --target llama-server -j $Jobs || exit /b 1"
) | Set-Content $batch -Encoding ascii
cmd.exe /c $batch
if ($LASTEXITCODE) { throw "build failed with exit code $LASTEXITCODE" }

New-Item -ItemType Directory $target | Out-Null
Copy-Item (Join-Path $build 'bin\*') $target -Include *.exe, *.dll
# CUDA runtime DLLs from the toolkit the binaries were linked against
Copy-Item "$($cuda.FullName)\bin\cudart64_12.dll", "$($cuda.FullName)\bin\cublas64_12.dll", "$($cuda.FullName)\bin\cublasLt64_12.dll" $target
$manifest = [ordered]@{ tag = $Tag; commit = $head; cuda_arch = $CudaArch; force_mmq = $true; built = (Get-Date).ToString('o');
    patches = @($patches | ForEach-Object { [ordered]@{ name = $_.Name; sha256 = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower() } });
    files = @(Get-ChildItem $target -File | ForEach-Object { [ordered]@{ name = $_.Name; bytes = $_.Length; sha256 = (Get-FileHash $_.FullName -Algorithm SHA256).Hash.ToLower() } }) }
$manifest | ConvertTo-Json -Depth 4 | Set-Content (Join-Path $target 'build-manifest.json') -Encoding utf8
Write-Output "installed $target"
