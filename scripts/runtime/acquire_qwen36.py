"""Acquire only the reviewed Qwen3.6 Q4/MTP GGUF; no engine or GPU is started."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import urllib.request

ROOT = Path(r'D:\Codex\strata')
DEST = Path(r'F:\Strata-data\models\qwen3.6-35b-a3b-ud-q4_k_xl')
REPO = 'unsloth/Qwen3.6-35B-A3B-MTP-GGUF'
NAME = 'Qwen3.6-35B-A3B-UD-Q4_K_XL.gguf'
SIZE = 22853663008
SHA256 = '55983c5a75a1ab969824077b3bb3de4146e82a9234072b48ad4e8f92ad3fe9f1'


def digest(path):
    h = hashlib.sha256()
    with path.open('rb', buffering=0) as source:
        while block := source.read(1024 * 1024):
            h.update(block)
    return h.hexdigest()


def acquire():
    raise RuntimeError('The Strata UD-Q4_K_XL model was retired by the user. Use the separately registered llama.cpp Q4_K_M model; do not reacquire this artifact.')
    for name in ('TEMP', 'TMP', 'TMPDIR'):
        os.environ[name] = str(ROOT / 'state/tmp')
    stage = ROOT / 'delivery-20261029'
    if not stage.is_dir() or DEST.resolve() != DEST:
        raise RuntimeError('Declared storage ownership is unavailable')
    if shutil.disk_usage('C:\\').free < 15 * 2**30 or shutil.disk_usage(ROOT).free < 16 * 2**30:
        raise RuntimeError('C:/D: storage guard failed')
    target = DEST / NAME
    if target.exists():
        if target.stat().st_size != SIZE or digest(target) != SHA256:
            raise RuntimeError('Existing model differs; preserve it')
        return {'path': str(target), 'sha256': SHA256, 'verified': True, 'reused': True}
    part = DEST / (NAME + '.partial')
    remaining = SIZE - (part.stat().st_size if part.exists() else 0)
    if remaining < 0 or shutil.disk_usage('F:\\').free - remaining < 15 * 2**30:
        raise RuntimeError('Model destination storage guard failed')
    manifest = stage / 'qwen36-download.json'
    if manifest.exists():
        identity = json.loads(manifest.read_text())
    else:
        with urllib.request.urlopen('https://huggingface.co/api/models/' + REPO, timeout=30) as response:
            metadata = json.load(response)
        identity = {'repository': REPO, 'revision': metadata['sha'], 'file': NAME,
                    'bytes': SIZE, 'sha256': SHA256, 'path': str(target),
                    'consumer': 'Qwen3.6 native Strata profile', 'state': 'acquiring'}
        manifest.write_text(json.dumps(identity, indent=2) + '\n')
    if identity['sha256'] != SHA256 or identity['file'] != NAME:
        raise RuntimeError('Download receipt differs; preserve for inspection')
    DEST.mkdir(parents=True, exist_ok=True)
    url = f'https://huggingface.co/{REPO}/resolve/{identity["revision"]}/{NAME}?download=true'
    for attempt in range(8):
        offset = part.stat().st_size if part.exists() else 0
        if offset == SIZE:
            break
        try:
            request = urllib.request.Request(url, headers={'Range': f'bytes={offset}-'} if offset else {})
            with urllib.request.urlopen(request, timeout=60) as response:
                if offset and (response.status != 206 or not response.headers.get('Content-Range', '').startswith(f'bytes {offset}-')):
                    raise RuntimeError('Server did not confirm exact resume offset')
                with part.open('ab', buffering=0) as output:
                    reported = offset
                    while block := response.read(1024 * 1024):
                        if output.tell() + len(block) > SIZE:
                            raise RuntimeError('Remote model exceeds reviewed size')
                        output.write(block)
                        if output.tell() - reported >= 512 * 1024**2:
                            reported = output.tell()
                            print(json.dumps({'downloaded': reported, 'total': SIZE}), flush=True)
                    os.fsync(output.fileno())
            if part.stat().st_size == SIZE:
                break
        except (OSError, TimeoutError) as error:
            print(json.dumps({'attempt': attempt + 1, 'error': type(error).__name__}), flush=True)
            if attempt == 7:
                raise
            time.sleep(min(2**attempt, 30))
    if part.stat().st_size != SIZE or digest(part) != SHA256:
        raise RuntimeError('Model hash/size failed; partial preserved as failure evidence')
    part.rename(target)
    identity.update(state='verified', verified=True)
    manifest.write_text(json.dumps(identity, indent=2) + '\n')
    return identity


if __name__ == '__main__':
    argparse.ArgumentParser(description=__doc__).parse_args()
    print(json.dumps(acquire()), flush=True)
