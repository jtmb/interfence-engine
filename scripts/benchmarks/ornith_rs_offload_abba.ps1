# Matched AB/BA on one engine build: A = canonical Ornith 128K arguments, B = A + --no-kv-offload with
# LLAMA_RS_OFFLOAD=1 (host attention KV, recurrent state kept on the device). Order A,B,B,A, frozen Pelican.
param(
    [Parameter(Mandatory = $true)][string]$Exe,
    [string]$Name = 'ornith-rs-offload',
    [string]$Prompts = 'pelican',
    [int]$Repeat = 1,
    [int]$RecallTokens = 0,
    [int]$RequestTimeout = 3600
)
$ErrorActionPreference = 'Stop'
if (-not $env:STRATA_ROOT) { throw 'Set STRATA_ROOT to the runtime root (the folder holding profiles\)' }
$repo = Split-Path (Split-Path $PSScriptRoot)
$ornith = Get-Content (Join-Path $env:STRATA_ROOT 'profiles\ornith-1.0-9b-q4-k-m-cuda-128k.json') -Raw | ConvertFrom-Json
if ($ornith.args[0] -ne '-m') { throw 'profile arguments must start with -m <model>' }
$model = $ornith.args[1]
$filtered = New-Object System.Collections.Generic.List[string]
$rest = @($ornith.args[2..($ornith.args.Count - 1)])
for ($i = 0; $i -lt $rest.Count; $i++) {
    if ($rest[$i] -in '--ctx-size', '--parallel') { $i++; continue }
    $filtered.Add($rest[$i])
}
$armA = @($filtered)
$armB = @($filtered) + '--no-kv-offload'
$env:PYTHONDONTWRITEBYTECODE = '1'
Remove-Item Env:LLAMA_RS_OFFLOAD -ErrorAction SilentlyContinue
foreach ($step in @(@('p1', 'A'), @('p2', 'B'), @('p3', 'B'), @('p4', 'A'))) {
    if ($step[1] -eq 'B') { $env:LLAMA_RS_OFFLOAD = '1'; $arm = $armB } else { Remove-Item Env:LLAMA_RS_OFFLOAD -ErrorAction SilentlyContinue; $arm = $armA }
    try {
        & python -B (Join-Path $repo 'scripts\benchmarks\ihm_screen.py') --name "$Name-$($step[0])-$($step[1])" `
            --exe $Exe --model $model --ctx 131072 --prompts $Prompts --repeat $Repeat --recall-tokens $RecallTokens `
            --request-timeout $RequestTimeout -- @arm
    } finally { Remove-Item Env:LLAMA_RS_OFFLOAD -ErrorAction SilentlyContinue }
}
