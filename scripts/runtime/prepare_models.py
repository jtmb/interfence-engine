"""Prepare the two Coder profiles without starting an engine or acquiring retired models."""
import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(r'D:\Codex\strata')

CONTROL = ROOT / 'candidate-0.1.52/control'
QUALIFIED_HASH = 'fc6e84e8e6f8ac335a669d0ed88df61a202b3725a8f86564e4f79ca1e7206c24'
UNCENSORED = 'qwen3.8-flash-next-coder-iq1_m-huihui-uncensored'
STANDARD = 'qwen3.8-flash-next-coder-iq1_m'
QWEN36 = 'qwen3.6-35b-a3b-ud-q4_k_xl'


def save(path, value):
    data = (json.dumps(value, indent=2) + '\n').encode()
    if path.exists() and path.read_bytes() == data:
        return
    if path.exists():
        raise RuntimeError(f'Existing catalog/profile differs; preserve {path}')
    path.write_bytes(data)


def main():
    original = ROOT / 'strata-coder-uncensored-latest.json'
    if hashlib.sha256(original.read_bytes()).hexdigest() != QUALIFIED_HASH:
        raise RuntimeError('Qualified profile differs; preserve it')
    cfg = json.loads(original.read_text('utf-8-sig'))
    profiles = ROOT / 'profiles'
    profiles.mkdir(exist_ok=True)
    normal = copy.deepcopy(cfg)
    normal['model_name'] = STANDARD
    normal['log'] = str(ROOT / 'runtime/coder-standard-engine.log')
    arities = {'--control-vector-scaled': 1, '--control-vector-layer-range': 2, '--cvec-mode': 1, '--cvec-dir': 1}
    arguments = iter(normal['args'])
    normal['args'] = []
    for arg in arguments:
        if arg in arities:
            for _ in range(arities[arg]):
                next(arguments)
        else:
            normal['args'].append(arg)
    normal_path = profiles / 'coder-standard.json'
    save(normal_path, normal)
    entries = [(UNCENSORED, 'Strata Coder — Uncensored', original),
               (STANDARD, 'Strata Coder — Standard', normal_path)]
    catalog = {'schema': 1, 'host': cfg['host'], 'port': cfg['port'], 'default_model': UNCENSORED,
               'idle_timeout_seconds': 300, 'models': {model: {'name': name, 'profile': str(path),
                   'profile_sha256': hashlib.sha256(path.read_bytes()).hexdigest()} for model, name, path in entries}}
    save(ROOT / 'models.json', catalog)
    print(json.dumps({'catalog': str(ROOT / 'models.json'), 'models': list(catalog['models']),
                      'qualified_profile_unchanged': True, 'engine_started': False}))


if __name__ == '__main__':
    main()
