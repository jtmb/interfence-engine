"""Reproducible verified release extraction; never touches installed Strata."""
import hashlib, json, os, pathlib, tarfile, zipfile, datetime, subprocess
ROOT = pathlib.Path(r'F:\Lean-AMD')
BASE = ROOT / 'strata'
RECEIPT = ROOT / 'evidence' / 'strata-candidate-stage-20261028.json'

def sha(stream):
    h = hashlib.sha256()
    for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
        h.update(block)
    return h.hexdigest()

def safe(base, name):
    if '\\' in name or ':' in name:
        raise ValueError(f'Unsafe archive path: {name}')
    p = (base / name).resolve()
    if not p.is_relative_to(base.resolve()):
        raise ValueError(f'Escaping archive path: {name}')
    return p

def main():
    old = json.loads((ROOT / 'evidence' / 'strata-latest-download-20261028.json').read_text('utf-8-sig'))
    record = dict(owner='01a18130-9906-7300-bbbb-c95240186afe', root=str(ROOT), volume='F: NTFS 1AF2BC8A Samsung 990 EVO',
                  utc=datetime.datetime.now(datetime.timezone.utc).isoformat(), status='started',
                  protected=[r'C:\Users\james\Strata', r'F:\Strata-data', str(ROOT / 'evidence')],
                  regeneration='Download recorded upstream URLs, verify SHA256, run stage_candidate.py',
                  consumer='Matched native Strata baseline/candidate qualification; retire nonselected engine after comparison and recovery recipe verified',
                  generated=['strata/candidate-0.1.52', 'strata/state', 'strata/research'], inventories=[], removed=[])
    RECEIPT.write_text(json.dumps(record, indent=2))
    try:
        for item in old['records']:
            archive = pathlib.Path(item['path'])
            with archive.open('rb') as f:
                if sha(f) != item['expectedSHA256']:
                    raise ValueError('Release digest mismatch')
            dest = BASE / 'candidate-0.1.52' / ('control' if archive.suffix == '.zip' else 'engine')
            if dest.exists():
                raise ValueError(f'Refuse overwrite: {dest}')
            dest.mkdir(parents=True)
            inventory = []
            if archive.suffix == '.zip':
                with zipfile.ZipFile(archive) as z:
                    for member in z.infolist():
                        p = safe(dest, member.filename)
                        if (member.external_attr >> 16) & 0o170000 == 0o120000:
                            raise ValueError('Archive symlink forbidden')
                        if member.is_dir():
                            p.mkdir(parents=True, exist_ok=True)
                            continue
                        p.parent.mkdir(parents=True, exist_ok=True)
                        with z.open(member) as inp, p.open('wb') as out:
                            while block := inp.read(4 * 1024 * 1024): out.write(block)
                        with z.open(member) as inp, p.open('rb') as actual:
                            digest = sha(inp)
                            if sha(actual) != digest: raise ValueError('Extraction mismatch')
                        inventory.append(dict(path=str(p), bytes=p.stat().st_size, sha256=digest))
            else:
                with tarfile.open(archive, 'r:gz') as t:
                    for member in t:
                        p = safe(dest, member.name)
                        if member.isdir():
                            p.mkdir(parents=True, exist_ok=True)
                            continue
                        if not member.isfile(): raise ValueError('Nonregular archive member forbidden')
                        p.parent.mkdir(parents=True, exist_ok=True)
                        h = hashlib.sha256()
                        with t.extractfile(member) as inp, p.open('wb') as out:
                            while block := inp.read(4 * 1024 * 1024):
                                h.update(block); out.write(block)
                        with p.open('rb') as actual:
                            if sha(actual) != h.hexdigest(): raise ValueError('Extraction mismatch')
                        inventory.append(dict(path=str(p), bytes=p.stat().st_size, sha256=h.hexdigest()))
            record['inventories'].append(dict(archive=str(archive), source=item['url'], archiveSHA256=item['expectedSHA256'], files=inventory))
            RECEIPT.write_text(json.dumps(record, indent=2))
            # Only these verified archives are disposable. No process may reference them.
            procs = subprocess.check_output(['powershell','-NoProfile','-Command', 'Get-CimInstance Win32_Process | Select-Object ProcessId,CommandLine | ConvertTo-Json -Compress'], text=True)
            if str(archive).lower() in procs.lower().replace('\\\\', '\\'):
                raise ValueError(f'Archive has active process reference: {archive}')
            if not archive.resolve().is_relative_to((BASE / 'downloads').resolve()): raise ValueError('Ownership failed')
            count = archive.stat().st_size
            archive.unlink()
            record['removed'].append(dict(path=str(archive), bytes=count, reason='Verified extraction; regeneration URL and digest retained'))
        record['status'] = 'extracted-verified'
    except Exception as error:
        record['status'] = 'failed-preserved'
        record['error'] = repr(error)
        raise
    finally:
        downloads = BASE / 'downloads'
        if downloads.exists() and not any(downloads.iterdir()): downloads.rmdir()
        RECEIPT.write_text(json.dumps(record, indent=2))
    print(json.dumps(dict(status=record['status'], extractedBytes=sum(f['bytes'] for x in record['inventories'] for f in x['files']), removed=record['removed'])))

if __name__ == '__main__': main()
