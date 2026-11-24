"""Configure the normal Kali OpenCode profile and import the existing key via stdin."""
import argparse
import base64
import json
from pathlib import Path
import re
import subprocess
import urllib.request
import uuid
import copy
import sys
sys.dont_write_bytecode = True
from monitor_bootstrap import request_json


def windows_key():
    # Captured pipe only: no secret in argv, shell history, source or config files.
    code = r"""$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Security
$path=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Strata\uncensored-api-key.dpapi'
$plain=[Security.Cryptography.ProtectedData]::Unprotect([IO.File]::ReadAllBytes($path),$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)
try {[Console]::Write([Text.Encoding]::UTF8.GetString($plain))} finally {[Array]::Clear($plain,0,$plain.Length)}
"""
    result = subprocess.run([
        '/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe',
        '-NoProfile', '-NonInteractive', '-EncodedCommand',
        base64.b64encode(code.encode('utf-16-le')).decode()
    ], capture_output=True, text=True, timeout=20)
    key = result.stdout.strip()
    if result.returncode or not re.fullmatch(r'[0-9a-f]{64}', key):
        diagnostic = re.sub(r'\b[0-9a-f]{64}\b', '[redacted]', result.stderr)[:1200]
        raise RuntimeError(f'Existing Windows DPAPI key could not be read (exit={result.returncode}, output_length={len(key)}); no credential changed. {diagnostic}')
    return key


def merge_provider(existing, desired):
    if existing is None:
        return copy.deepcopy(desired)
    expected = copy.deepcopy(desired)
    previous = copy.deepcopy(existing)
    # Only the owned three aliases evolve. Preserve unrelated aliases/options;
    # refuse a different endpoint/package or an alias pointing at other weights.
    for field in ('package', 'env', 'settings'):
        if previous.get(field) != expected[field]:
            raise RuntimeError('Existing Strata connection differs; preserve it for review')
    for alias, model in expected['models'].items():
        current = previous.setdefault('models', {}).get(alias)
        if current and current.get('modelID') != model['modelID']:
            raise RuntimeError('Existing Strata model alias differs; preserve it')
        if current:
            revised = copy.deepcopy(current)
            revised['name'] = model['name']
            if alias == 'qwen36-q4':
                variants = revised.setdefault('variants', [])
                for variant in model.get('variants', []):
                    if variant['id'] != 'mtp-greedy':
                        continue
                    owned = next((v for v in variants if v['id'] == variant['id']), None)
                    if owned is not None and owned != variant:
                        raise RuntimeError('Existing MTP variant differs; preserve it for review')
                    if owned is None:
                        variants.append(copy.deepcopy(variant))
            previous['models'][alias] = revised
        else:
            previous['models'][alias] = model
    return previous


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base-url', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'http://(?:127\.0\.0\.1|192\.168\.\d+\.\d+):8082/v1', args.base_url):
        raise ValueError('Use the existing local Strata endpoint on port8082')
    binary = Path.home() / '.opencode/bin/opencode'
    if not binary.is_file():
        raise RuntimeError('Install native OpenCode in the default user location first')
    repo = Path(__file__).resolve().parents[2].parent/'strata'
    sample = json.loads((repo / 'examples/opencode/strata-v2.json').read_text())
    config_path = Path.home() / '.config/opencode/opencode.json'
    config_path.parent.mkdir(parents=True, exist_ok=True)
    config = json.loads(config_path.read_text()) if config_path.exists() else {}
    provider = sample['providers']['strata']
    provider['settings']['baseURL'] = args.base_url
    provider = merge_provider(config.get('providers', {}).get('strata'), provider)
    config.setdefault('providers', {})['strata'] = provider
    # Provider registration must not pin new chats to Strata.
    # Preserve any explicit user default; otherwise native selection applies.
    plugin = {'package': (repo / 'plugins/strata').as_uri(),
              'options': {'providerID': 'strata', 'baseURL': args.base_url, 'idleTimeoutSeconds': 300}}
    plugins = config.setdefault('plugins', [])
    previous = [p for p in plugins if isinstance(p, dict) and p.get('package') == plugin['package']]
    if previous and previous != [plugin]:
        raise RuntimeError('Existing Strata plugin options differ; preserve them for review')
    if not previous:
        plugins.append(plugin)
    # Store no key here. OpenCode itself owns its credential database.
    if not config_path.exists() or json.loads(config_path.read_text()) != config:
        if config_path.exists():
            active = subprocess.run([str(binary), 'api', 'GET', '/api/session/active'],
                                    capture_output=True, text=True, check=True, timeout=45)
            if json.loads(active.stdout)['data']:
                raise RuntimeError('OpenCode is active; preserve its config and retry setup when idle')
        config_path.write_text(json.dumps(config, indent=2) + '\n')
        config_path.chmod(0o600)
    catalog = subprocess.run([str(binary), 'api', 'GET', '/api/integration'],
                             capture_output=True, text=True, check=True, timeout=45)
    integrations = json.loads(catalog.stdout)['data']
    integration = next((x for x in integrations if x['id'] == 'strata'), None)
    if not integration:
        raise RuntimeError('Native OpenCode did not admit the sample Strata provider')
    key = windows_key()
    request = urllib.request.Request(args.base_url + '/models', headers={'Authorization': 'Bearer ' + key})
    with urllib.request.urlopen(request, timeout=10) as response:
        models = json.load(response)['data']
    expected_models = {provider['models'][name]['modelID'] for name in sample['providers']['strata']['models']}
    if not expected_models.issubset({m['id'] for m in models}):
        raise RuntimeError('Authenticated endpoint did not advertise all three reviewed models')
    imported = False
    if not integration.get('connections'):
        entry = {'id': 'cred_' + uuid.uuid4().hex, 'integrationID': 'strata',
                 'label': 'Strata Windows existing key', 'active': True,
                 'value': {'type': 'key', 'key': key}}
        result = subprocess.run([str(binary), 'auth', 'import'], input=json.dumps([entry]),
                                capture_output=True, text=True, timeout=45)
        if result.returncode:
            raise RuntimeError('OpenCode stdin credential import failed: ' + result.stderr.replace(key, '[redacted]'))
        imported = True
    # Complete the shared local-provider suite from the legacy bootstrap entry.
    windows_repo = subprocess.run(['wslpath', '-w', str(repo)], capture_output=True,
                                  text=True, check=True).stdout.strip()
    installer = str(Path(__file__).resolve().parents[2]).replace('/mnt/c/','C:/').replace('/','\\') + r'\scripts\runtime\configure-local-plugins.py'
    updated = subprocess.run(['/mnt/d/Codex/strata/candidate-0.1.52/control/python/python.exe',
                              '-X', 'utf8', '-B', installer], capture_output=True, text=True, timeout=90)
    if updated.returncode:
        raise RuntimeError('Local provider setup failed; sessions preserved: ' + updated.stderr[:800])
    # Backend setup alone cannot certify a browser's separate login. Verify the
    # protected monitor endpoint, then make the required Codex handoff explicit.
    monitor_origin = args.base_url.removesuffix('/v1')
    try:
        metrics = request_json(monitor_origin, '/metrics', key)
        if not isinstance(metrics.get('live'), dict):
            raise RuntimeError('Strata monitor telemetry is unavailable')
    finally:
        key = None
    commands = subprocess.run([str(binary), 'api', 'GET', '/api/command'],
                              capture_output=True, text=True, check=True, timeout=45)
    if not any(x['name'] == 'strata-monitor' for x in json.loads(commands.stdout)['data']):
        raise RuntimeError('Native monitor command is not active; reload OpenCode when idle and rerun setup')
    activity = subprocess.run([str(binary), 'api', 'GET', '/api/session/active'],
                              capture_output=True, text=True, check=True, timeout=45)
    print(json.dumps({'configured_model': config['model'], 'available_models': sorted(expected_models), 'config': str(config_path),
                      'native_credential_imported': imported, 'authenticated_models_check': True,
                      'authenticated_monitor_check': True, 'monitor_url': monitor_origin + '/#monitor',
                      'browser': 'Codex in-app browser only', 'browser_verified': False,
                      'opencode_active_sessions': len(json.loads(activity.stdout)['data']),
                      'required_agent_bootstrap': str(repo / 'docs/operations/bootstrap.md'),
                      'storage': 'Default Kali OpenCode user directories; no custom mounts or drives'}))


if __name__ == '__main__':
    main()
