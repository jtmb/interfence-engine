"""Register local providers in native Kali, preserving credentials and user models.

Run with the installed D: Python on Windows. No inference or downloads.
"""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
sys.dont_write_bytecode = True

from monitor_bootstrap import protected_key, request_json

ROOT = Path(__file__).resolve().parents[2]
DATA = Path(r'D:\Codex\strata')
BINARY = '/root/.opencode/bin/opencode'
MOUNT = '/mnt/c/Users/james/OneDrive/Documents/ChatGPT/strata'


def kali(*args, data=None):
    result = subprocess.run(['wsl.exe', '-d', 'kali-linux', '--', *args], input=data,
                            capture_output=True, text=True, timeout=60)
    if result.returncode: raise RuntimeError('Native Kali operation failed: ' + result.stderr[:500])
    return result.stdout


def main():
    if json.loads(kali(BINARY, 'api', 'GET', '/api/session/active'))['data']:
        raise RuntimeError('OpenCode has active work; no configuration changed')
    path = '/root/.config/opencode/opencode.json'
    before = json.loads(kali('cat', path))
    config = copy.deepcopy(before)
    catalog_path = DATA / 'models.json'
    catalog = json.loads(catalog_path.read_text())
    origin = f'http://{catalog["host"]}:{catalog["port"]}'
    key = protected_key()
    if request_json(origin, '/v1/status', key)['activity']['in_flight']:
        raise RuntimeError('Controller has active work; no configuration changed')
    inventory = json.loads(subprocess.run([str(Path.home()/'.lmstudio/bin/lms.exe'), 'ls', '--json'],
        capture_output=True, text=True, check=True, timeout=30).stdout)
    defaults = Path.home()/'.lmstudio/.internal/user-concrete-model-default-config'
    lm_models = {}
    lm_mapping = {}
    generated = []
    for model in inventory:
        if model['type'] != 'llm': continue
        model_key = model['modelKey']
        alias = hashlib.sha256(model_key.encode()).hexdigest()[:12]
        native_id = 'lmstudio:' + model_key
        context = min(model.get('maxContextLength') or 32768, 131072)
        saved = defaults/(model.get('indexedModelIdentifier', model['path'])+'.json')
        if not saved.is_file(): saved = defaults/(model_key+'.json')
        if saved.is_file():
            for field in json.loads(saved.read_text(encoding='utf-8-sig')).get('load', {}).get('fields', []):
                if field['key'] == 'llm.load.contextLength': context = field['value']
        lm_models[alias] = {'modelID': native_id, 'name': model['displayName'],
            'limit': {'context': context, 'output': min(16384, context//2)},
            'capabilities': {'tools': bool(model.get('trainedForToolUse')),
                             'input': ['text'], 'output': ['text']}}
        lm_mapping[alias] = native_id
        profile = DATA/'profiles'/('lmstudio-'+alias+'.json')
        value = {'engine': 'lmstudio', 'model_key': model_key, 'port': 1234,
                 'model_name': native_id, 'max_context': context,
                 'tokenizer_sdk': str(Path.home()/'OneDrive/Documents/ChatGPT/lm-studio-mcps-setup/node_modules/@lmstudio/sdk/dist/index.cjs')}
        if profile.exists() and any(v != value.get(k) for k,v in json.loads(profile.read_text()).items()):
            raise RuntimeError('Existing LM Studio profile differs; preserved')
        profile.write_text(json.dumps(value, indent=2)+'\n')
        generated.append(str(profile))
        catalog['models'][native_id] = {'name': model['displayName'], 'profile': str(profile),
            'profile_sha256': hashlib.sha256(profile.read_bytes()).hexdigest()}
    providers = config.setdefault('providers', {})
    base = copy.deepcopy(providers['strata'])
    for name, title, models in (
        ('llamacpp', 'llama.cpp local', {'qwen9b': copy.deepcopy(base['models']['qwen9b'])}),
        ('lmstudio', 'LM Studio', lm_models),
    ):
        desired = {'name': title, 'package': base['package'], 'env': ['STRATA_API_KEY'],
                   'settings': copy.deepcopy(base['settings']), 'models': models}
        if name in providers and providers[name] != desired:
            raise RuntimeError(f'Existing {name} provider differs; preserved')
        providers[name] = desired
    # Preserve the old strata/qwen9b alias for existing sessions. New llama.cpp
    # selections have a separate provider, without rewriting native history.
    plugins = config.setdefault('plugins', [])
    hey_options = next((copy.deepcopy(p.get('options', {})) for p in plugins if isinstance(p, dict) and p.get('package', '').rstrip('/').endswith('/plugins/hey-dummy')), {})
    owned = {'strata', 'hey-dummy', 'local-status', 'llamacpp', 'lmstudio'}
    plugins[:] = [p for p in plugins if not (isinstance(p, dict)
        and any(p.get('package', '').rstrip('/').endswith('/plugins/'+name) for name in owned))]
    plugins.insert(0, {'package': 'file://'+MOUNT+'/plugins/hey-dummy', 'options': hey_options})
    for name in ('strata', 'llamacpp', 'lmstudio'):
        options = {'providerID': name, 'baseURL': origin+'/v1', 'idleTimeoutSeconds': 300}
        if name == 'lmstudio': options['models'] = lm_mapping
        plugins.append({'package': 'file://'+MOUNT+'/plugins/'+name, 'options': options})
    plugins.append({'package': 'file://'+MOUNT+'/plugins/local-status', 'options': {}})
    receipt = DATA/'delivery-20261029/hey-dummy-config-before.json'
    if not receipt.exists(): receipt.write_text(json.dumps({'opencode': before, 'catalog': json.loads(catalog_path.read_text())}, indent=2))
    # Repeat admission check immediately before installing a configuration.
    if json.loads(kali(BINARY, 'api', 'GET', '/api/session/active'))['data']:
        raise RuntimeError('OpenCode became active; installation deferred')
    catalog_path.write_text(json.dumps(catalog, indent=2)+'\n')
    kali('python3', '-c', 'import sys,pathlib; p=pathlib.Path(sys.argv[1]); p.write_text(sys.stdin.read()); p.chmod(0o600)',
         path, data=json.dumps(config, indent=2)+'\n')
    # Supported native credential importer; key stays in captured stdin only.
    integrations = json.loads(kali(BINARY, 'api', 'GET', '/api/integration'))['data']
    import uuid
    entries = []
    for name in ('llamacpp', 'lmstudio'):
        existing = next((item for item in integrations if item['id'] == name), {})
        if not existing.get('connections'):
            entries.append({'id': 'cred_'+uuid.uuid4().hex, 'integrationID': name,
                'label': 'Local controller existing key', 'active': True, 'value': {'type': 'key', 'key': key}})
    if entries: kali(BINARY, 'auth', 'import', data=json.dumps(entries))
    key = None
    result = {'providers': ['strata', 'llamacpp', 'lmstudio'], 'lmstudioChatModels': len(lm_models),
              'embeddingModelsExcluded': sum(m['type'] != 'llm' for m in inventory),
              'profiles': generated, 'benchmarks': False, 'modelsLoaded': False}
    (DATA/'delivery-20261029/hey-dummy-install.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result))


if __name__ == '__main__': main()
