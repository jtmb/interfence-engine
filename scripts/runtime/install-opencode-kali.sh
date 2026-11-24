#!/usr/bin/env bash
# Official native V2 package; use the normal Kali user installation and state.
set -euo pipefail
version=2.2.1
url="https://registry.npmjs.org/@opencode/cli-linux-x64/-/cli-linux-x64-${version}.tgz"
integrity='sha512-ZqNT3vfRDp+/o7plz7X5+Vb5abnxnuflRQwQ2t2sXIaoAd8Lja24D+7z8ruZRN9XfZabUfvBYuDLx4xBuuanfg=='
destination="$HOME/.opencode/bin/opencode"
if [[ -e "$destination" ]]; then
  echo 'An OpenCode installation already exists; preserve it and review before upgrading.' >&2
  exit 1
fi
# Budget download + extraction + final binary, all on the existing Kali filesystem.
c_free=$(/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -NonInteractive -Command '(Get-PSDrive C).Free')
python3 - "$c_free" "$HOME" <<'PY'
import os,sys
floor=15*1024**3; peak=768*1024**2
if int(sys.argv[1].strip())-peak < floor:
    raise RuntimeError('C: cannot retain 15 GiB after the complete install peak')
if os.stat('/tmp').st_dev != os.stat(sys.argv[2]).st_dev:
    raise RuntimeError('Install and scratch must stay on the same existing Kali filesystem')
disk=os.statvfs('/tmp')
if disk.f_bavail*disk.f_frsize-peak < floor:
    raise RuntimeError('Kali filesystem cannot retain 15 GiB after the install peak')
PY
scratch=$(mktemp -d /tmp/strata-opencode-install-XXXXXXXX)
cleanup() {
  python3 - "$scratch" <<'PY'
import json, os, pathlib, shutil, sys
p=pathlib.Path(sys.argv[1])
if p.resolve()!=p or p.parent!=pathlib.Path('/tmp') or not p.name.startswith('strata-opencode-install-'):
    raise RuntimeError('Installer cleanup containment failed; preserve target')
entries=list(p.rglob('*'))
if any(x.is_symlink() or x.resolve()!=x for x in entries):
    raise RuntimeError('Installer scratch has reparse links; preserve target')
for proc in pathlib.Path('/proc').iterdir():
    if not proc.name.isdigit() or int(proc.name)==os.getpid():continue
    try:
        cmd=(proc/'cmdline').read_bytes()
        references=[str((proc/'cwd').resolve()),(proc/'maps').read_text()]
        references.extend(str(fd.resolve()) for fd in (proc/'fd').iterdir())
    except (FileNotFoundError,ProcessLookupError):continue
    if str(p).encode() in cmd or any(str(p) in ref for ref in references):
        raise RuntimeError('Active installer scratch reference; preserve target')
if any(str(p) in line for line in pathlib.Path('/proc/self/mountinfo').read_text().splitlines()):
    raise RuntimeError('Installer scratch has a mount reference; preserve target')
size=sum(x.stat().st_size for x in entries if x.is_file())
shutil.rmtree(p)
print(json.dumps({'cleanup_removed_path':str(p),'removed_bytes':size,'regeneration':'Pinned official package URL and integrity in install-opencode-kali.sh'}))
PY
}
trap cleanup EXIT
curl -fsSL --retry 2 "$url" -o "$scratch/package.tgz"
python3 - "$scratch/package.tgz" "$integrity" <<'PY'
import base64,hashlib,pathlib,sys,tarfile
p=pathlib.Path(sys.argv[1]);actual='sha512-'+base64.b64encode(hashlib.sha512(p.read_bytes()).digest()).decode()
if actual!=sys.argv[2]:raise RuntimeError('Official npm package integrity mismatch')
with tarfile.open(p) as archive:
    member=archive.getmember('package/bin/opencode')
    if not member.isfile():raise RuntimeError('Expected native executable missing')
    binary=p.parent/'opencode'
    with archive.extractfile(member) as source,binary.open('xb') as target:
        target.write(source.read())
    binary.chmod(0o755)
print('Official package integrity verified')
PY
curl -fsSL https://opencode.ai/v2/install -o "$scratch/install.sh"
bash "$scratch/install.sh" --binary "$scratch/opencode"
python3 - "$scratch/opencode" "$destination" <<'PY'
import hashlib,pathlib,sys
a,b=map(pathlib.Path,sys.argv[1:])
if hashlib.sha256(a.read_bytes()).digest()!=hashlib.sha256(b.read_bytes()).digest():
    raise RuntimeError('Installed native binary does not match verified package')
print('Installed binary SHA256:',hashlib.sha256(b.read_bytes()).hexdigest())
PY
"$destination" --version
