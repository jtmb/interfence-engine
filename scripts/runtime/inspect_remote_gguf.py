"""Inspect a pinned public GGUF prefix without fetching/loading the weight body."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import shutil
import struct
import urllib.parse
import urllib.request

from qwen36_allocation_guard import ROOT


def inspect(repo, revision, name, size, local_path=None, retain_chat_template=False, retain_token_types=False):
    maximum = 16 * 2**20
    if shutil.disk_usage('C:\\').free < 15 * 2**30 or shutil.disk_usage(ROOT).free < 15 * 2**30 + maximum:
        raise RuntimeError('Header-inspection storage guard')
    url = 'https://huggingface.co/' + repo + '/resolve/' + revision + '/' + urllib.parse.quote(name) + '?download=true'
    if local_path is not None:
        path=Path(local_path)
        if path.stat().st_size!=size:raise RuntimeError('Local artifact size differs')
        with path.open('rb') as source:data=source.read(maximum)
    else:
        request = urllib.request.Request(url, headers={'Range': f'bytes=0-{maximum-1}'})
        with urllib.request.urlopen(request, timeout=60) as response:
            if response.status != 206 or response.headers.get('Content-Range') != f'bytes 0-{maximum-1}/{size}':
                raise RuntimeError('Pinned bounded prefix not confirmed')
            data = response.read(maximum + 1)
    if len(data) != maximum:
        raise RuntimeError('Bounded prefix length differs')
    cursor = 0

    def take(n):
        nonlocal cursor
        end = cursor + n
        if n < 0 or end > len(data):
            raise RuntimeError('Metadata exceeds bounded prefix; do not infer absent tensors')
        raw = data[cursor:end]
        cursor = end
        return raw

    def number(fmt):
        return struct.unpack('<' + fmt, take(struct.calcsize('<' + fmt)))[0]

    def string():
        return take(number('Q')).decode('utf-8')

    formats = {0: 'B', 1: 'b', 2: 'H', 3: 'h', 4: 'I', 5: 'i', 6: 'f', 7: '?', 10: 'Q', 11: 'q', 12: 'd'}

    def value(kind, retain=True):
        if kind in formats:
            result = number(formats[kind])
            return result if retain else None
        if kind == 8:
            raw = take(number('Q'))
            return raw.decode('utf-8') if retain else None
        if kind == 9:
            subtype, count = number('I'), number('Q')
            if count > 10_000_000:
                raise RuntimeError('Unbounded metadata array')
            if subtype in formats:
                raw = take(count * struct.calcsize('<' + formats[subtype]))
                if retain and retain_token_types and key=='tokenizer.ggml.token_type':
                    if subtype!=5:raise RuntimeError('Expected signed int32 token types')
                    return list(struct.unpack('<'+str(count)+'i',raw))
                return {'count': count, 'subtype': subtype} if retain else None
            for _ in range(count):
                value(subtype, False)
            return {'count': count, 'subtype': subtype} if retain else None
        raise RuntimeError('Unknown GGUF metadata type ' + str(kind))

    if take(4) != b'GGUF' or number('I') != 3:
        raise RuntimeError('Expected GGUFv3')
    tensor_count, fields = number('Q'), number('Q')
    metadata, token_hashes = {}, {}
    for _ in range(fields):
        key, kind = string(), number('I')
        start = cursor
        keep = key.startswith(('general.', 'qwen35.', 'qwen35moe.'))
        keep = keep or key in ('tokenizer.ggml.model', 'tokenizer.ggml.pre', 'tokenizer.ggml.eos_token_id', 'tokenizer.ggml.bos_token_id')
        keep = keep or (retain_chat_template and key == 'tokenizer.chat_template')
        keep = keep or (retain_token_types and key == 'tokenizer.ggml.token_type')
        result = value(kind, keep)
        if keep:
            metadata[key] = result
        if key.startswith('tokenizer.'):
            token_hashes[key] = hashlib.sha256(data[start:cursor]).hexdigest()
    tensors = []
    for _ in range(tensor_count):
        tensor_name = string()
        dimensions = number('I')
        if dimensions > 8:
            raise RuntimeError('Invalid tensor dimensions')
        shape = [number('Q') for _ in range(dimensions)]
        tensors.append({'name': tensor_name, 'shape': shape, 'type': number('I'), 'offset': number('Q'), 'elements': math.prod(shape)})
    return {'repo': repo, 'revision': revision, 'file': name,
        'artifact_bytes': size, 'prefix_bytes': len(data), 'prefix_sha256': hashlib.sha256(data).hexdigest(),
        'header_end': cursor, 'metadata': metadata, 'tokenizer_field_sha256': token_hashes,
        'tensor_count': tensor_count, 'tensor_type_counts': dict(Counter(x['type'] for x in tensors)),
        'tensors': tensors, 'model_loaded': False, 'full_artifact_downloaded': False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--repo', required=True)
    p.add_argument('--revision', required=True)
    p.add_argument('--file', required=True)
    p.add_argument('--bytes', type=int, required=True)
    p.add_argument('--output', required=True, type=Path)
    a = p.parse_args()
    if not a.output.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError('Metadata output outside existing task root')
    if a.output.exists():
        raise RuntimeError('Existing header evidence preserved; read it before another network fetch')
    document = inspect(a.repo, a.revision, a.file, a.bytes)
    document['file'] = a.file
    with a.output.open('x') as f:
        f.write(json.dumps(document, indent=2) + '\n')
    print(json.dumps({k: document[k] for k in ('repo', 'revision', 'file', 'header_end', 'metadata', 'tensor_count', 'tensor_type_counts')}, indent=2))


if __name__ == '__main__':
    main()
