param(
 [Parameter(Mandatory)][ValidatePattern('^tps2-[a-z0-9-]+$')][string]$Label,
 [ValidateSet('intervals','graph','cache')][string]$Task='intervals',
 [int]$Repeat=2,[int]$Spec=4,[string]$MinP='0.5',[string]$Cache='4100',
 [int]$KvResident=0,[ValidateSet('','0','1')][string]$Pin='',
 [ValidateSet('','0','1')][string]$SharedStream='',
 [string]$Pcie='', [int]$RamAdapt=0, [int]$Workers=0,
 [string]$Prefill='auto',[int]$Ring=0,[string]$RepairFrom='',
 [ValidateSet('general','public-source-zero','frozen-cache-clock')][string]$RepairFeedback='general',[int]$RepairRequestIndex=-1,
 [ValidateSet('none','low')][string]$Reasoning='none',
 [ValidateSet('control','installed')][string]$Base='control',
 [int]$PoolTasks=0,[ValidateSet('','first','last','sibling')][string]$HostCore='',
 [switch]$ExactSingleton,[switch]$NoHostWorker,[switch]$SpecCost,[switch]$AdaptOverlap,[switch]$AsyncAdapt,
 [ValidateRange(0,4096)][int]$AdaptSwaps=0,[ValidateRange(0,1024)][int]$AdaptEvery=0,
 [ValidateRange(0.25,4.0)][double]$ResidentGiB=4.0,[int]$MinLoadedVramMiB=0,
 [switch]$Lifecycle,[switch]$OpenCode
)
$ErrorActionPreference='Stop'
$root='F:\Lean-AMD\strata'
$disk=Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='F:'"
if($disk.VolumeSerialNumber -ne '1AF2BC8A') {throw 'Owned volume mismatch'}
$free=@(Get-PSDrive C,F)
if(($free|Where-Object Name -eq 'C').Free -lt 15GB -or ($free|Where-Object Name -eq 'F').Free -lt (15GB+100MB)) {throw 'Stage disk floor failed'}
$fixture=if($Task -eq 'intervals') {'candidate052-buffered-near'} else {"runtime-accepted-$Task"}
$basePath=if($Base -eq 'control') {"$root\recovery\strata-coder-uncensored.pre-tps2.json"} else {"$root\strata-coder-uncensored-latest.json"}
$argsList=@('-B',"$root\experiment.py",'--label',$Label,'--engine','new','--base-config',$basePath,'--near','--fixture-from',$fixture,'--repeat',"$Repeat",'--host-floor-gib','0','--task',$Task,'--spec',"$Spec",'--cache',$Cache,'--kv-resident',"$KvResident","--arg=--spec-min-p=$MinP")
$argsList+=@('--prefill',$Prefill)
if($Ring -gt 0) {$argsList+=@('--env',"STRATA_PREFILL_RING=$Ring")}
if($RepairFrom -ne '') {if($RepairFrom -notmatch '^tps2-[a-z0-9-]+$') {throw 'Invalid correction reference'};$argsList+=@('--repair-from',$RepairFrom,'--repair-request-index',"$RepairRequestIndex")}
$argsList+=@('--repair-feedback',$RepairFeedback)
$argsList+=@('--reasoning-effort',$Reasoning)
$argsList+=@('--resident-gib',$ResidentGiB.ToString([Globalization.CultureInfo]::InvariantCulture))
if($MinLoadedVramMiB -gt 0) {$argsList+=@('--min-loaded-vram-mib',"$MinLoadedVramMiB")}
if($Pin -ne '') {$argsList+=@('--env',"STRATA_RESIDENT_PIN=$Pin")}
if($SharedStream -ne '') {$argsList+=@('--env',"STRATA_SH_STREAM=$SharedStream")}
if($Pcie -ne '') {$argsList+="--arg=--pcie-frac=$Pcie"}
if($RamAdapt -gt 0) {$argsList+=@('--env',"STRATA_RAM_ADAPT=$RamAdapt")}
if($Workers -gt 0) {$argsList+=@('--workers',"$Workers")}
if($PoolTasks -gt 0) {$argsList+="--arg=--pool-tasks=$PoolTasks"}
if($HostCore -ne '') {$argsList+="--arg=--host-core=$HostCore"}
if($ExactSingleton) {$argsList+=@('--env','STRATA_CPU_IQ_ALL_EXACT1=1')}
if($NoHostWorker) {$argsList+='--no-host-worker'}
if($SpecCost) {$argsList+=@('--env','STRATA_SPEC_COST=1')}
if($AdaptOverlap) {$argsList+=@('--env','STRATA_ADAPT_OVERLAP=1','--env','STRATA_ADAPT_OVERLAP_RESIDENT=1')}
if($AdaptSwaps -gt 0) {$argsList+="--arg=--adapt-swaps=$AdaptSwaps"}
if($AdaptEvery -gt 0) {$argsList+="--arg=--adapt-every=$AdaptEvery"}
if($AsyncAdapt) {$argsList+='--arg=--adapt-async=1'}
if($Lifecycle) {$argsList+='--lifecycle'}
if($OpenCode) {$argsList+='--opencode'}
$invocation="F:\Lean-AMD\evidence\strata-$Label-invocation.json"
if(Test-Path -LiteralPath $invocation) {throw 'Invocation already exists; no replay'}
$harnessHashes=@('experiment.py','verify_intervals.py','verify_graph_independent.py','verify_cache_independent.py','check_context_keys.py')|ForEach-Object {Get-FileHash -LiteralPath (Join-Path $root $_)|Select-Object Path,Hash}
@{utc=[DateTime]::UtcNow.ToString('o');python="$root\candidate-0.1.52\control\python\python.exe";args=$argsList;harnessHashes=@($harnessHashes);beforeFree=@($free|Select-Object Name,Free)}|ConvertTo-Json -Depth 4|Set-Content -LiteralPath $invocation -Encoding utf8
$settings=@{PYTHONDONTWRITEBYTECODE='1';PYTHONNOUSERSITE='1';PYTHONUTF8='1';TEMP="$root\state\tmp";TMP="$root\state\tmp";TMPDIR="$root\state\tmp"}
$prior=@{}
try {
 foreach($key in $settings.Keys) {$prior[$key]=[Environment]::GetEnvironmentVariable($key,'Process');[Environment]::SetEnvironmentVariable($key,$settings[$key],'Process')}
 & "$root\candidate-0.1.52\control\python\python.exe" @argsList
 $code=$LASTEXITCODE
 if($code -ne 0) {throw "Experiment exited $code; inspect retained receipt"}
} finally {
 try {
  $receipt="F:\Lean-AMD\evidence\strata-$Label.json"
  if(Test-Path -LiteralPath $receipt) {
   $r=Get-Content -LiteralPath $receipt -Raw|ConvertFrom-Json
   if($r.server_stopped -and @($r.children_after_unload).Count -eq 0) {& "$root\reconcile-tps2-temp.ps1" -Label $Label | Out-Null}
   else {Write-Warning "Owned process retirement unconfirmed; preserve exact scratch for $Label"}
  }
 } finally {foreach($key in $prior.Keys) {[Environment]::SetEnvironmentVariable($key,$prior[$key],'Process')}}
}
