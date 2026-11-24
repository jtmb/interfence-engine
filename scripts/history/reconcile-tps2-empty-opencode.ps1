$ErrorActionPreference='Stop'
$root='F:\Lean-AMD\strata\opencode'
$targets=@("$root\cache","$root\config","$root\state")
$out='F:\Lean-AMD\evidence\strata-tps2-empty-opencode-cleanup.json'
if(Test-Path -LiteralPath $out) {throw 'Preserve cleanup evidence; no retry'}
$r=[ordered]@{utc=[DateTime]::UtcNow.ToString('o');owner='01a18130-9906-7300-bbbb-c95240186afe';root=$root;regeneration='opencode_native.py and verify_opencode_reopen.py recreate their process-scoped directories; pinned native OpenCode recreates empty internal children';removed=@();retained=@();removedBytes=0;linuxRecoveryBytes=0;beforeFree=@(Get-PSDrive C,F|Select-Object Name,Free);linuxChecks=@()}
try {
 if(@(Get-CimInstance Win32_Process|Where-Object {$_.Name -eq 'opencode.exe' -or $_.Name -match 'docker|podman|containerd'}).Count) {throw 'Active native/container consumer requires preservation'}
 $running=@(& wsl.exe --list --running --quiet|ForEach-Object {($_ -replace "`0",'').Trim()}|Where-Object {$_})
 if($LASTEXITCODE -ne 0) {throw 'Running Linux namespace inventory unavailable'}
 $scan=@'
import json,os,pathlib
refs=[];denied=[];needle='lean-amd/strata'
for proc in pathlib.Path('/proc').iterdir():
    if not proc.name.isdigit():continue
    try: links=[proc/'cwd',proc/'root',*(proc/'fd').iterdir()]
    except FileNotFoundError:continue
    except PermissionError:denied.append(proc.name);continue
    for link in links:
        try: value=os.readlink(link)
        except FileNotFoundError:continue
        except PermissionError:denied.append(proc.name);continue
        if needle in value.lower().replace('\\','/'):refs.append(dict(pid=proc.name,kind=link.name,path=value))
    try: mounts=(proc/'mountinfo').read_text()
    except FileNotFoundError:continue
    except PermissionError:denied.append(proc.name);continue
    if needle in mounts.lower().replace('\\','/'):refs.append(dict(pid=proc.name,kind='mountinfo',path='Owned Strata ancestor referenced'))
print(json.dumps(dict(complete=not denied,references=refs,denied=sorted(set(denied)))))
'@
 foreach($distro in $running) {
  $raw=& wsl.exe -d $distro -u root --exec python3 -B -c $scan
  if($LASTEXITCODE -ne 0) {throw "Linux reference check unavailable in running $distro"}
  $proof=$raw|ConvertFrom-Json;$r.linuxChecks+=@{distro=$distro;result=$proof}
  if(-not $proof.complete -or $proof.references.Count) {throw 'Linux open path/mount reference safety check failed'}
 }
 foreach($path in $targets) {
  if(-not(Test-Path -LiteralPath $path)) {continue}
  try {
   if((Resolve-Path -LiteralPath $path).ProviderPath -cne $path -or -not $path.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) {throw 'Containment mismatch'}
   foreach($parent in @('F:\Lean-AMD','F:\Lean-AMD\strata',$root)) {if((Get-Item -LiteralPath $parent).Attributes -band [IO.FileAttributes]::ReparsePoint) {throw 'Reparse ancestor'}}
   $items=@(Get-Item -LiteralPath $path)+@(Get-ChildItem -LiteralPath $path -Recurse -Force)
   if(@($items|Where-Object { -not $_.PSIsContainer -or $_.Name -eq '.git' -or ($_.Attributes -band [IO.FileAttributes]::ReparsePoint)}).Count) {throw 'Nonempty, tracked or reparse output preserved'}
   if(@(Get-CimInstance Win32_Process|Where-Object {$_.ProcessId -ne $PID -and $_.CommandLine -like "*$path*"}).Count) {throw 'Active Windows process reference'}
   foreach($item in @($items|Sort-Object {$_.FullName.Length} -Descending)) {Remove-Item -LiteralPath $item.FullName -Force -ErrorAction Stop;$r.removed+=@{path=$item.FullName;bytes=0}}
  } catch {$r.retained+=@{path=$path;reason=$_.Exception.Message}}
 }
} catch {foreach($path in $targets) {if(Test-Path -LiteralPath $path) {$r.retained+=@{path=$path;reason=$_.Exception.Message}}}}
finally {$r.afterFree=@(Get-PSDrive C,F|Select-Object Name,Free);$r|ConvertTo-Json -Depth 8|Set-Content -LiteralPath $out -Encoding utf8}
[pscustomobject]@{removedEntries=$r.removed.Count;removedBytes=0;retained=$r.retained}
