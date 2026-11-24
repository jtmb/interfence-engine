$ErrorActionPreference='Stop'
$root='F:\Lean-AMD\strata\state'
$targets=@("$root\hf","$root\torch")
$out='F:\Lean-AMD\evidence\strata-tps2-final-empty-cleanup.json'
if(Test-Path -LiteralPath $out) {throw 'Preserve prior reconciliation; no retry'}
$r=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');owner='01a18130-9906-7300-bbbb-c95240186afe';root=$root;regeneration='experiment.environment() recreates diagnostic HF/Torch cache directories; installed launcher uses other retained state directories';removed=@();retained=@();removedBytes=0;linuxRecoveryBytes=0;beforeFree=@(Get-PSDrive C,F|Select-Object Name,Free)}
try {
 if(@(Get-CimInstance Win32_Process|Where-Object {$_.Name -eq 'strata.exe' -or $_.Name -eq 'opencode.exe' -or $_.Name -match 'docker|podman|containerd'}).Count) {throw 'Active model/native/container consumer preserved'}
 $envScan=@'
import json,pathlib,psutil
root=r'F:\Lean-AMD\strata'.lower();targets={root+'\\state\\hf',root+'\\state\\hf\\hub',root+'\\state\\torch'};refs=[]
for p in psutil.process_iter(['exe']):
    if p.info['exe'] and p.info['exe'].lower().startswith(root+'\\'):
        for k,v in p.environ().items():
            if v.lower().rstrip('\\/') in targets:refs.append(dict(pid=p.pid,path=v))
print(json.dumps(refs))
'@
 $refs=& 'F:\Lean-AMD\strata\candidate-0.1.52\control\python\python.exe' -B -c $envScan
 if($LASTEXITCODE -ne 0 -or @($refs|ConvertFrom-Json).Count) {throw 'Live task process still references diagnostic environment directories'}
 $r.taskEnvironmentReferences=@($refs|ConvertFrom-Json)
 # Reuse the reviewed read-only /proc scanner source; do not rerun its deletion script.
 $tokens=$null;$errors=$null
 $ast=[System.Management.Automation.Language.Parser]::ParseFile('F:\Lean-AMD\strata\reconcile-tps2-empty-opencode.ps1',[ref]$tokens,[ref]$errors)
 if($errors.Count) {throw 'Reviewed Linux scanner source cannot be parsed'}
 $assignment=$ast.Find({param($node) $node -is [System.Management.Automation.Language.AssignmentStatementAst] -and $node.Left.Extent.Text -eq '$scan'},$true)
 $scan=$assignment.Right.PipelineElements[0].Expression.Value
 if(-not $scan -or $scan -notlike '*mountinfo*') {throw 'Reviewed Linux scanner missing'}
 $r.linuxChecks=@()
 foreach($distro in @(& wsl.exe --list --running --quiet|ForEach-Object {($_ -replace "`0",'').Trim()}|Where-Object {$_})) {
  $raw=& wsl.exe -d $distro -u root --exec python3 -B -c $scan
  if($LASTEXITCODE -ne 0) {throw 'Linux reference check unavailable'}
  $proof=$raw|ConvertFrom-Json;$r.linuxChecks+=@{distro=$distro;result=$proof}
  if(-not $proof.complete -or $proof.references.Count) {throw 'Linux reference check failed'}
 }
 foreach($path in $targets) {
  if(-not(Test-Path -LiteralPath $path)) {continue}
  try {
   if((Resolve-Path -LiteralPath $path).ProviderPath -cne $path -or -not $path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) {throw 'Containment mismatch'}
   foreach($parent in @('F:\Lean-AMD','F:\Lean-AMD\strata',$root)) {if((Get-Item -LiteralPath $parent).Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Reparse ancestor'}}
   $items=@(Get-Item -LiteralPath $path)+@(Get-ChildItem -LiteralPath $path -Recurse -Force)
   if(@($items|Where-Object {-not $_.PSIsContainer -or $_.Name -eq '.git' -or ($_.Attributes -band [IO.FileAttributes]::ReparsePoint)}).Count) {throw 'Nonempty/tracked/reparse target retained'}
   if(@(Get-CimInstance Win32_Process|Where-Object {$_.ProcessId -ne $PID -and $_.CommandLine -like "*$path*"}).Count) {throw 'Active command reference'}
   foreach($item in @($items|Sort-Object {$_.FullName.Length} -Descending)) {Remove-Item -LiteralPath $item.FullName -Force -ErrorAction Stop;$r.removed+=@{path=$item.FullName;bytes=0}}
  } catch {$r.retained+=@{path=$path;reason=$_.Exception.Message}}
 }
} catch {foreach($path in $targets) {if(Test-Path -LiteralPath $path) {$r.retained+=@{path=$path;reason=$_.Exception.Message}}}}
finally {$r.afterFree=@(Get-PSDrive C,F|Select-Object Name,Free);$r|ConvertTo-Json -Depth 8|Set-Content -LiteralPath $out -Encoding utf8}
[pscustomobject]@{removedEntries=$r.removed.Count;removedBytes=0;retained=$r.retained}
