"""Read-only Strata monitor preflight; protected key output is an explicit pipe-only mode."""
import argparse
import ctypes
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

DEFAULT_PROFILE = Path(r'D:\Codex\strata\strata-coder-uncensored-latest.json')


def origin_of(profile):
    host, port = profile['host'], profile['port']
    if not isinstance(host, str) or not re.fullmatch(r'[A-Za-z0-9.-]+', host):
        raise ValueError('Invalid configured Strata host')
    if not isinstance(port, int) or isinstance(port, bool) or not 1 <= port <= 65535:
        raise ValueError('Invalid configured Strata port')
    return f'http://{host}:{port}'


def require_origin(profile, requested):
    expected = origin_of(profile)
    if requested != expected:
        raise ValueError('Credential destination must exactly match the configured Strata origin')
    return expected


def validate_protected_key(key):
    # Existing credentials may be opaque/base64 bearer tokens, not only hex.
    # Reject whitespace/header injection; never trim or rewrite the owner's key.
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9._~+/-]{32,256}={0,2}',key):
        raise RuntimeError('Existing protected credential has an unexpected format')
    return key


def protected_key():
    if os.name != 'nt':
        raise RuntimeError('Use the installed Windows Python for Windows DPAPI access')

    class Blob(ctypes.Structure):
        _fields_ = [('size', ctypes.c_ulong), ('data', ctypes.POINTER(ctypes.c_ubyte))]

    path = Path(os.environ['LOCALAPPDATA']) / 'Strata' / 'uncensored-api-key.dpapi'
    raw = path.read_bytes()
    buffer = ctypes.create_string_buffer(raw)
    source = Blob(len(raw), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    output = Blob()
    crypt = ctypes.WinDLL('crypt32', use_last_error=True)
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    crypt.CryptUnprotectData.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(Blob)]
    crypt.CryptUnprotectData.restype = ctypes.c_int
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    if not crypt.CryptUnprotectData(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)):
        raise RuntimeError('Existing protected credential is unavailable')
    try:
        key = ctypes.string_at(output.data, output.size).decode('utf-8')
        return validate_protected_key(key)
    finally:
        ctypes.memset(output.data, 0, output.size)
        kernel.LocalFree(output.data)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_):
        return None


def request_json(origin, path, key=None):
    # No proxy or redirects: an origin-bound credential cannot follow a redirect.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    request = urllib.request.Request(origin + path,
        headers={'Authorization': 'Bearer ' + key} if key else {})
    with opener.open(request, timeout=10) as response:
        return json.load(response)


def inspect_monitor(profile, key_reader=protected_key):
    origin = origin_of(profile)
    health = request_json(origin, '/health')
    allowed = {profile['model_name']}
    catalog = DEFAULT_PROFILE.parent / 'models.json'
    if catalog.is_file() and health.get('controller') == 1:
        allowed.update(json.loads(catalog.read_text('utf-8-sig'))['models'])
    if health.get('service') != 'strata' or health.get('model') not in allowed or health.get('max_context') != 131072:
        raise RuntimeError('Endpoint identity does not match the qualified Strata profile')
    key = key_reader()
    try:
        status = request_json(origin, '/v1/status', key)
        metrics = request_json(origin, '/metrics', key)
    finally:
        key = None
    active = status.get('activity', {}).get('in_flight')
    if type(status.get('loaded')) is not bool or type(active) is not int or active < 0 or not isinstance(metrics.get('live'), dict):
        raise RuntimeError('Incomplete monitor or lifecycle status')
    return {'monitor_url': origin + '/#monitor', 'authenticated_metrics': True,
            'loaded': status['loaded'], 'in_flight': active,
            'browser': 'Codex in-app browser only', 'browser_verified': False,
            'next_step': 'Verify the visible Codex monitor; authenticate only if needed. A preflight is not browser acceptance.',
            'model_load_requested': False, 'model_unload_requested': False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--profile', type=Path, default=DEFAULT_PROFILE)
    parser.add_argument('--credential-stdout', action='store_true', help='Sensitive: capture only in memory for authorized browser field entry')
    parser.add_argument('--origin', help='Exact configured destination, required in credential pipe mode')
    args = parser.parse_args()
    profile = json.loads(args.profile.read_text(encoding='utf-8-sig'))
    if args.credential_stdout:
        require_origin(profile, args.origin)  # Refuse another origin before decrypting.
        key = protected_key()
        try:
            sys.stdout.write(key)
        finally:
            key = None
    else:
        result = inspect_monitor(profile)
        activity = subprocess.run(['wsl.exe', '-d', 'kali-linux', '--',
            '/root/.opencode/bin/opencode', 'api', 'GET', '/api/session/active'],
            capture_output=True, text=True, check=True, timeout=20)
        result['opencode_active_sessions'] = len(json.loads(activity.stdout)['data'])
        result['unload_deferred'] = result['in_flight'] > 0 or result['opencode_active_sessions'] > 0
        print(json.dumps(result))


if __name__ == '__main__':
    try:
        main()
    except Exception:
        # Network/library errors can contain bodies or headers; keep diagnostics fixed.
        print('Strata monitor bootstrap failed; verify the configured endpoint and existing protected key. No model or credential changed.', file=sys.stderr)
        sys.exit(1)
