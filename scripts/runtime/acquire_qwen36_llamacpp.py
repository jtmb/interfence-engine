"""Acquire a pinned user-selected local model; never start an engine."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import time
import urllib.error
import urllib.request

from qwen36_allocation_guard import ROOT
from model_library import owned_model_path

DEST = Path(r'F:\models\unsloth\Qwen3.6-35B-A3B-MTP-GGUF')
REPO = 'unsloth/Qwen3.6-35B-A3B-MTP-GGUF'
REVISION = '5bc3e238d916f48a861bac2f8a1990a0e9b7e98d'
NAME = 'Qwen3.6-35B-A3B-UD-Q4_K_M.gguf'
SIZE = 22663387424
SHA256 = '0b21525e972670ed59e1812e170b27c26355381f0656ecc4e25617ece7dac58b'
RECEIPT = ROOT / 'unsloth-q4km-acquisition.json'
ARTIFACTS = {
    'cybertiel-35b-q4xl-mtp': (Path(r'F:\models\peculiar-ragdoll\Cyber-Tiel-Coder-35B-A3B-GGUF-MTP'),
        'peculiar-ragdoll/Cyber-Tiel-Coder-35B-A3B-GGUF-MTP','b62212407346cb7aafcc8d2788a1844555002fd3',
        'Cyber-Tiel-Coder-35B-A3B-MTP-UD-Q4_K_XL.gguf',22749880640,
        '0bbcf3cc9be4c976bad20e641baf629dad9c178d39ebdc9cd72129179943c06a',
        ROOT/'2026-11-05_cybertiel-mtp-q4xl-acquisition.json','User-selected CyberTiel UD-Q4_K_XL MTP setup; no benchmarks'),
    'bonsai2-27b-q2': (Path(r'F:\models\prism-ml\Ternary-Bonsai-2-27B-gguf'),
        'prism-ml/Ternary-Bonsai-2-27B-gguf','94dd51cdbbec5309ed8b76a12f3268bc4fdceb93',
        'Ternary-Bonsai-2-27B-Q2_0.gguf',7626008928,
        '4f99aed01b8a877e153f9aa6569a4440fe17c59701cc0953e36d7f460549e70e',
        ROOT/'2026-11-02_bonsai-q2-acquisition.json','User-selected native ternary Bonsai model setup'),
    'qwopus-coder-flash-iq4xs': (Path(r'F:\models\mradermacher\Qwopus3.8-27B-Coder-Flash-i1-GGUF'),
        'mradermacher/Qwopus3.8-27B-Coder-Flash-i1-GGUF','4b6d18f0564fa883e4109b0a89aa1e442a8286fb',
        'Qwopus3.8-27B-Coder-Flash.i1-IQ4_XS.gguf',15309041600,
        '823952864057845a6edffc201f5d4ebe902098763f0efc1756f4c35f45a3f023',
        ROOT/'2026-11-02_qwopus-iq4xs-acquisition.json','User-selected Qwopus IQ4_XS guarded comparison'),
    'qwopus-coder-flash-q3kl': (Path(r'F:\models\mradermacher\Qwopus3.8-27B-Coder-Flash-i1-GGUF'),
        'mradermacher/Qwopus3.8-27B-Coder-Flash-i1-GGUF','4b6d18f0564fa883e4109b0a89aa1e442a8286fb',
        'Qwopus3.8-27B-Coder-Flash.i1-Q3_K_L.gguf',14559801280,
        'a0a04c2fde102c33a63691e3a6672a8f2c720b98ba47e9a23273aae2a3cca16b',
        ROOT/'2026-11-02_qwopus-q3kl-acquisition.json','User-authorized Qwopus Q3 floor comparison'),
    'unsloth-qwen36': (DEST, REPO, REVISION, NAME, SIZE, SHA256, RECEIPT,
        'Hey Dummy guarded Qwen3.6 llama.cpp optimization'),
    'qwopus-coder-flash': (Path(r'F:\models\Jackrong\Qwopus3.8-27B-Coder-Flash-GGUF'),
        'Jackrong/Qwopus3.8-27B-Coder-Flash-GGUF', '603caf4c1aba9490ec01c4188feb07842f2088d2',
        'Qwopus3.8-27B-Coder-Flash-Q4_K_M.gguf', 16810715392,
        '847849a72f535b119fd21a3db63cca3a0340775bf14005acda9b415771d0c565',
        ROOT / 'qwopus-coder-flash-q4km-acquisition.json', 'User-selected Qwopus Coder Flash guarded setup'),
}
DEST=Path(owned_model_path(str(DEST)))
ARTIFACTS={key:((Path(owned_model_path(str(value[0]))),*value[1:])
               if key!='qwopus-coder-flash-q3kl' else value) for key,value in ARTIFACTS.items()}


def disk_guard(remaining):
    if shutil.disk_usage('C:\\').free < 15 * 2**30:
        raise RuntimeError('C: free-space guard')
    if shutil.disk_usage(ROOT).free < 15 * 2**30 + 128 * 2**20:
        raise RuntimeError('D: output-root free-space guard')
    if shutil.disk_usage('F:\\').free - remaining < 15 * 2**30:
        raise RuntimeError('F: permanent-model free-space guard')


def digest(path):
    h = hashlib.sha256()
    with path.open('rb', buffering=0) as source:
        while block := source.read(8 * 2**20):
            h.update(block)
    return h.hexdigest()


def acquire(selection='unsloth-qwen36'):
    if selection=='qwopus-coder-flash-q3kl':
        raise RuntimeError('Current Qwopus floor is IQ4_XS; preserve historical Q3, no new acquisition')
    DEST, REPO, REVISION, NAME, SIZE, SHA256, RECEIPT, owner = ARTIFACTS[selection]
    if not ROOT.is_dir() or DEST.resolve() != DEST:
        raise RuntimeError('Existing output root/permanent destination unavailable')
    for key in ('TEMP', 'TMP', 'TMPDIR'):
        if not Path(os.environ.get(key, '')).resolve().is_relative_to(Path(r'D:\Codex\strata')):
            raise RuntimeError('Temporary storage outside declared root')
    target = DEST / NAME
    part = DEST / (NAME + '.partial')
    identity = {'repository': REPO, 'revision': REVISION, 'file': NAME,
                'bytes': SIZE, 'sha256': SHA256, 'path': str(target),
                'owner': owner,
                'generated_root': str(ROOT), 'physical_volume': 'D: NTFS BC35429A',
                'permanent_volume': 'F: NTFS 1AF2BC8A',
                'peak_new_permanent_bytes': SIZE, 'peak_generated_bytes': 128 * 2**20,
                'consumer': 'Selected local-model benchmarks and provider profile; speculation only when verified in the artifact',
                'regeneration': 'This pinned acquisition helper; no duplicate weight cache',
                'protected': ['existing weights', 'Strata routes/profiles/defaults', '9B profile', 'original stopped report']}
    if RECEIPT.exists():
        before = json.loads(RECEIPT.read_text())
        if any((owned_model_path(before.get(k)) if k=='path' else before.get(k)) != identity[k] for k in ('revision', 'sha256', 'path', 'bytes')):
            raise RuntimeError('Different acquisition ownership; preserved')
    elif part.exists():
        raise RuntimeError('Unowned partial file; preserved')
    if target.exists():
        if target.stat().st_size != SIZE or digest(target) != SHA256:
            raise RuntimeError('Existing target differs; preserved')
        identity.update(state='verified', reused=True, verified_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
        # Keep the original acquisition receipt as historical evidence.
        if not RECEIPT.exists():RECEIPT.write_text(json.dumps(identity, indent=2) + '\n')
        return identity
    offset = part.stat().st_size if part.exists() else 0
    if offset > SIZE:
        raise RuntimeError('Partial exceeds selected artifact size; preserved')
    disk_guard(SIZE - offset)
    identity['state'] = 'acquiring'
    RECEIPT.write_text(json.dumps(identity, indent=2) + '\n')
    DEST.mkdir(parents=True, exist_ok=True)
    url = f'https://huggingface.co/{REPO}/resolve/{REVISION}/{NAME}?download=true'
    for attempt in range(8):
        offset = part.stat().st_size if part.exists() else 0
        if offset == SIZE:
            break
        disk_guard(SIZE - offset)
        try:
            request = urllib.request.Request(url, headers={'Range': f'bytes={offset}-{SIZE-1}'})
            with urllib.request.urlopen(request, timeout=60) as response:
                if response.status != 206 or not response.headers.get('Content-Range', '').startswith(f'bytes {offset}-'):
                    raise RuntimeError('Exact download offset not confirmed')
                with part.open('ab', buffering=0) as output:
                    reported = offset
                    while block := response.read(2**20):
                        if output.tell() + len(block) > SIZE:
                            raise RuntimeError('Remote artifact exceeds pinned size')
                        output.write(block)
                        if output.tell() - reported >= 2**30:
                            reported = output.tell()
                            disk_guard(SIZE - reported)
                            print(json.dumps({'downloaded': reported, 'total': SIZE}), flush=True)
                    os.fsync(output.fileno())
        except (OSError, TimeoutError, urllib.error.URLError) as error:
            # Do not print signed redirect URLs or credential-bearing exceptions.
            print(json.dumps({'attempt': attempt + 1, 'error': type(error).__name__,
                              'http_status': getattr(error, 'code', None)}), flush=True)
            if attempt == 7:
                raise RuntimeError('Download unavailable; owned partial retained for resume') from None
            time.sleep(min(2**attempt, 30))
    if not part.exists() or part.stat().st_size != SIZE:
        raise RuntimeError('Incomplete artifact; owned partial retained')
    print(json.dumps({'state': 'verifying_full_local_sha256', 'bytes': SIZE}), flush=True)
    if digest(part) != SHA256:
        raise RuntimeError('Full-file SHA256 mismatch; preserve failure source')
    part.rename(target)
    identity.update(state='verified', reused=False, verified_utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    RECEIPT.write_text(json.dumps(identity, indent=2) + '\n')
    return identity


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', choices=[k for k in ARTIFACTS if k!='qwopus-coder-flash-q3kl'], default='unsloth-qwen36')
    print(json.dumps(acquire(parser.parse_args().model)), flush=True)
