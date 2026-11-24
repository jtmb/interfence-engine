"""Explicit, pinned benchmark data setup. Never execute dataset or model code."""
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
import uuid
import zipfile

DATA = Path(r'D:\Codex\strata\benchmark-data')
MMLU_REV = 'c30699e8356da336a370243923dbaf21066bb9fe'
GSM_REV = '3101c7d5072418e28b9008a6636bde82a006892c'
SOURCES = {
    'mmlu': dict(url=f'https://huggingface.co/datasets/cais/mmlu/resolve/{MMLU_REV}/all/test-00000-of-00001.parquet',
                 digest='74a41822ce7d3def56e1682f958469c04642a5336a5ce912fa375fdb90fb25d7',
                 size=3504718, revision=MMLU_REV, license='MIT', count=14042,
                 setup_description='3.5 MB MMLU test data (MIT) plus 26.2 MB pinned PyArrow parser (Apache 2.0). No inference.'),
    'gsm8k': dict(url=f'https://raw.githubusercontent.com/openai/grade-school-math/{GSM_REV}/grade_school_math/data/test.jsonl',
                  digest='e4c2ff4942b9a78bd74f04141224c11e28d12dc9', git_blob=True,
                  size=749738, revision=GSM_REV, license='MIT', count=1319,
                  setup_description='0.75 MB pinned GSM8K test data (MIT). No additional parser or inference.'),
}
# Official PyPI 21.0.0 cp312 Windows x64 wheel, not an unpinned pip invocation.
ARROW = dict(url='https://files.pythonhosted.org/packages/71/30/f3795b6e192c3ab881325ffe172e526499eb3780e306a15103a2764916a2/pyarrow-21.0.0-cp312-cp312-win_amd64.whl',
             digest='cf56ec8b0a5c8c9d7021d6fd754e688104f9ebebf1bf4449613c9531f5346a18', size=26203175)


def read_json(path, maximum=32*1024*1024):
    if path.is_symlink() or path.stat().st_size > maximum:
        raise ValueError('Benchmark file is linked or exceeds its size bound')
    return json.loads(path.read_bytes())


def atomic_json(path, value):
    temporary = path.with_name(path.name+'.'+uuid.uuid4().hex+'.next')
    try:
        with temporary.open('x', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, allow_nan=False)
            stream.flush(); os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if temporary.exists(): temporary.unlink()


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, message, headers, newurl):
        host = urllib.parse.urlsplit(newurl)
        if host.scheme != 'https' or not (host.hostname == 'huggingface.co' or
                (host.hostname or '').endswith(('.hf.co', '.huggingface.co', '.xethub.hf.co'))):
            raise ValueError('Dataset redirect is outside the reviewed HTTPS hosts')
        return super().redirect_request(request, fp, code, message, headers, newurl)


def download(spec, path):
    """No controller credentials, proxies, user URLs, remote scripts or shell."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), SafeRedirect())
    with opener.open(urllib.request.Request(spec['url'], headers={'User-Agent':'Strata-benchmark-data/1'}), timeout=60) as response:
        with path.open('xb') as stream:
            total = 0
            while block := response.read(1024*1024):
                total += len(block)
                if total > spec['size']: raise ValueError('Dataset download exceeds pinned length; retained')
                stream.write(block)
    raw = path.read_bytes()
    digest = (hashlib.sha1(b'blob '+str(len(raw)).encode()+b'\0'+raw).hexdigest()
              if spec.get('git_blob') else hashlib.sha256(raw).hexdigest())
    if len(raw) != spec['size'] or digest != spec['digest']:
        raise ValueError('Dataset identity mismatch; download retained, never used')


class DatasetStore:
    def __init__(self, root=DATA, owner=None): self.root = Path(root); self.owner=owner

    def status(self, name):
        if name not in SOURCES: raise ValueError('Unknown benchmark dataset')
        try:
            directory = self.root/name
            manifest = read_json(directory/'manifest.json', 16384)
            ready = (manifest['revision'] == SOURCES[name]['revision'] and
                     manifest['rows_sha256'] == sha(directory/'questions.json') and
                     manifest['count'] == SOURCES[name]['count'])
            return {'ready':ready, 'count':manifest['count'], 'revision':manifest['revision']}
        except (OSError, ValueError, KeyError):
            return {'ready':False, 'count':SOURCES[name]['count'], 'revision':SOURCES[name]['revision']}

    def prepare(self, name):
        if name not in SOURCES: raise ValueError('Unknown benchmark dataset')
        if self.status(name)['ready']: return self.status(name)
        if self.root.is_symlink(): raise ValueError('Linked dataset root refused')
        self.root.mkdir(parents=True, exist_ok=True)
        drive = self.root.anchor
        if shutil.disk_usage(drive).free < 16*2**30:
            raise ValueError('Keep at least 15 GiB on the runtime drive after the 1 GiB dataset estimate')
        if os.name == 'nt' and shutil.disk_usage('C:\\').free < 15*2**30:
            raise ValueError('Dataset setup requires 15 GiB free on C:')
        final = self.root/name
        if final.exists():
            raise ValueError('Incomplete or changed dataset installation preserved; no overwrite')
        directory = self.root/(name+'-setup-'+uuid.uuid4().hex[:12])
        directory.mkdir()
        # Keep failures as receipts; only exact known successful download scratch is removed.
        try:
            source = directory/'source.download'
            download(SOURCES[name], source)
            if name == 'gsm8k':
                rows = []
                for index, line in enumerate(source.read_text('utf-8').splitlines()):
                    item = json.loads(line)
                    answer = item['answer'].rsplit('#### ', 1)[-1].strip()
                    if not re.fullmatch(r'-?\d[\d,]*(?:\.\d+)?', answer): raise ValueError('Unexpected GSM8K target')
                    rows.append({'id':str(index), 'question':item['question'], 'answer':answer})
            else:
                if sys.version_info[:2] != (3, 12) or os.name != 'nt':
                    raise ValueError('Pinned MMLU parser requires the owned CPython 3.12 Windows x64 runtime')
                parser = self.root/'pyarrow-21.0.0-cp312'
                if not parser.exists():
                    wheel = directory/'parser.whl'; download(ARROW, wheel)
                    staging = self.root/('pyarrow-setup-'+uuid.uuid4().hex[:12]); staging.mkdir()
                    with zipfile.ZipFile(wheel) as archive:
                        entries = archive.infolist()
                        if len(entries)>2000 or sum(item.file_size for item in entries)>250*1024*1024:
                            raise ValueError('Parser archive exceeds bounds')
                        for item in entries:
                            if ('\\' in item.filename or ':' in item.filename or
                                    not (staging/item.filename).resolve().is_relative_to(staging.resolve()) or
                                    (item.external_attr >> 16) & 0o170000 == 0o120000):
                                raise ValueError('Unsafe parser archive path')
                        archive.extractall(staging)
                    atomic_json(staging/'installation.json', {'wheel_sha256':ARROW['digest']})
                    staging.rename(parser)
                    wheel.unlink()
                if read_json(parser/'installation.json')['wheel_sha256'] != ARROW['digest']:
                    raise ValueError('Parser installation identity differs')
                if self.owner is None: raise ValueError('MMLU conversion requires the existing controller process owner')
                converted = directory/'converted.json'
                child = subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__).resolve()),
                    '--convert-mmlu',str(parser),str(source),str(converted)],
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=4|0x08000000,
                    env={key:value for key,value in os.environ.items() if key.upper() in
                         ('SYSTEMROOT','WINDIR','TEMP','TMP','TMPDIR','PATH','PATHEXT','COMSPEC')})
                try:
                    import psutil
                    self.owner.attach(child)
                    psutil.Process(child.pid).resume()
                    _,stderr=child.communicate(timeout=120)
                    atomic_json(directory/'conversion-result.json',{'exit':child.returncode,
                        'stderr':stderr.decode('utf-8',errors='replace')[-4000:]})
                    if child.returncode: raise ValueError('Pinned MMLU conversion failed; evidence preserved')
                finally:
                    if child.poll() is None: child.kill(); child.communicate(timeout=15)
                rows = read_json(converted); converted.unlink()
            if len(rows) != SOURCES[name]['count']: raise ValueError('Dataset row count differs')
            atomic_json(directory/'questions.json', rows)
            atomic_json(directory/'manifest.json', {'revision':SOURCES[name]['revision'],
                'license':SOURCES[name]['license'], 'count':len(rows), 'source_sha256':sha(source),
                'rows_sha256':sha(directory/'questions.json')})
            source.unlink()
            directory.rename(final)
            return self.status(name)
        except BaseException:
            atomic_json(directory/'setup-failed.json', {'status':'failed_preserved', 'automatic_retry':False})
            raise

    def tasks(self, name, count):
        if not self.status(name)['ready']: raise ValueError('Download and verify this dataset first')
        rows = read_json(self.root/name/'questions.json')
        indices = list(range(len(rows))); random.Random(42).shuffle(indices)
        return [rows[index] for index in indices[:count]]


if __name__ == '__main__':
    if len(sys.argv) != 5 or sys.argv[1] != '--convert-mmlu': raise SystemExit('Conversion arguments required')
    sys.path.insert(0, sys.argv[2])
    import pyarrow.parquet as parquet
    rows = [{'id':str(index), 'question':row['question'], 'choices':row['choices'],
             'answer':'ABCD'[int(row['answer'])], 'subject':row['subject']}
            for index, row in enumerate(parquet.read_table(sys.argv[3]).to_pylist())]
    atomic_json(Path(sys.argv[4]), rows)
