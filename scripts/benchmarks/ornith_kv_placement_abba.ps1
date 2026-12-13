# Matched AB/BA screen: installed Ornith 128K profile (A) vs the same profile with explicit host KV (B).
#
# A = exact canonical MOD-03 131072 arguments (Q8 KV on the device; over-commits a 6 GB card).
# B = A plus --no-kv-offload (same Q8 KV at 131072, held in host RAM; attention layers on the CPU).
# Same exe, model, prompt (frozen Pelican), sampling, guards and runner for both arms. Order A,B,B,A.
param(
    [string]$Name = 'ornith-kv-placement',
    [int]$Repeat = 1,
    [string]$Prompts = 'pelican'
)
$ErrorActionPreference = 'Stop'
$repo = Split-Path (Split-Path $PSScriptRoot)
if (-not $env:STRATA_ROOT) { throw 'Set STRATA_ROOT to the runtime root (the folder holding profiles\)' }
$profilePath = Join-Path $env:STRATA_ROOT 'profiles\ornith-1.0-9b-q4-k-m-cuda-128k.json'
$ornith = Get-Content $profilePath -Raw | ConvertFrom-Json
if ($ornith.args[0] -ne '-m') { throw 'profile arguments must start with -m <model>' }
$exe = $ornith.exe
$model = $ornith.args[1]
# canonical arguments after "-m <model>", minus --ctx-size (the runner passes -c) and --parallel (runner passes -np 1)
$args0 = @($ornith.args[2..($ornith.args.Count - 1)])
$filtered = New-Object System.Collections.Generic.List[string]
for ($i = 0; $i -lt $args0.Count; $i++) {
    if ($args0[$i] -in '--ctx-size', '--parallel') { $i++; continue }
    $filtered.Add($args0[$i])
}
$armA = @($filtered)
$armB = @($filtered) + '--no-kv-offload'
$env:PYTHONDONTWRITEBYTECODE = '1'
# the exact reviewed base model and engine package, verified once before any arm
$expected = & python -B -c "import sys; sys.path.insert(0, sys.argv[1]); import nvidia_models as m; a = [x for x in m.declaration('MOD-03').artifacts if x.filename == sys.argv[2]][0]; print(a.sha256)" (Join-Path $repo 'scripts\runtime') (Split-Path $model -Leaf)
$actual = (Get-FileHash $model -Algorithm SHA256).Hash.ToLower()
if ($actual -ne $expected.Trim()) { throw "model digest $actual differs from the reviewed MOD-03 declaration" }
if ((Get-FileHash $exe -Algorithm SHA256).Hash.ToLower() -ne $ornith.exe_sha256) { throw 'engine differs from the profile pin' }
Write-Output "verified model $actual and engine $($ornith.exe_sha256)"
foreach ($step in @(@('p1', 'A'), @('p2', 'B'), @('p3', 'B'), @('p4', 'A'))) {
    $arm = if ($step[1] -eq 'A') { $armA } else { $armB }
    & python -B (Join-Path $repo 'scripts\benchmarks\ihm_screen.py') --name "$Name-$($step[0])-$($step[1])" `
        --exe $exe --model $model --ctx 131072 --prompts $Prompts --repeat $Repeat --request-timeout 3600 `
        -- @arm
}
