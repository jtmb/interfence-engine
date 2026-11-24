"""Read-only /proc checks in the already-running Ubuntu; no inference, stops, or mounts."""
import errno,json,os,pathlib,time
needle='/mnt/f/Lean-AMD/generated';findings=[];errors=[];checked=0
def match(pid,kind,text):
    if needle in text:findings.append(dict(pid=pid,kind=kind,reference=text if kind!='cmdline' else 'command references owned generated root'))
for proc in pathlib.Path('/proc').iterdir():
    if not proc.name.isdigit() or int(proc.name) in (os.getpid(),os.getppid()):continue
    pid=int(proc.name);checked+=1
    try:
        match(pid,'cmdline',(proc/'cmdline').read_bytes().replace(b'\0',b' ').decode(errors='replace'))
        for key in ('cwd','root'):
            try:match(pid,key,os.readlink(proc/key))
            except FileNotFoundError:pass
        for fd in (proc/'fd').iterdir():
            try:match(pid,'fd',os.readlink(fd))
            except FileNotFoundError:pass
        for line in (proc/'maps').read_text().splitlines():
            if needle in line:match(pid,'mapping',line.split(maxsplit=5)[-1])
    except (FileNotFoundError,ProcessLookupError):pass
    except OSError as ex:
        if ex.errno not in (errno.ENOENT,errno.ESRCH):errors.append(dict(pid=pid,error=str(ex)))
result=dict(utc=time.time(),distribution=os.environ.get('WSL_DISTRO_NAME'),root=needle,processesChecked=checked,findings=findings,errors=errors,passed=not findings and not errors,operation='Read-only inspection in already-running Ubuntu; no process stopped or model/GPU initialized')
pathlib.Path('/mnt/f/Lean-AMD/evidence/strata-linux-generated-references.json').write_text(json.dumps(result,indent=2))
print(json.dumps(result))
