"""Migrate the owned single-model service only when native OpenCode and Strata are idle."""
import json
import argparse
from pathlib import Path
import subprocess
import sys
import time

from monitor_bootstrap import protected_key, request_json

ROOT = Path(r'D:\Codex\strata')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wait', action='store_true', help='Wait for existing work to become idle; never interrupt it')
    options = parser.parse_args()
    catalog = json.loads((ROOT / 'models.json').read_text())
    origin = f'http://{catalog["host"]}:{catalog["port"]}'
    key = protected_key()
    try:
        notified = False
        stable = 0
        while True:
            status = request_json(origin, '/v1/status', key)
            active = subprocess.run(['wsl.exe', '-d', 'kali-linux', '--', '/root/.opencode/bin/opencode',
                'api', 'GET', '/api/session/active'], capture_output=True, text=True, check=True, timeout=30)
            busy = bool(json.loads(active.stdout)['data'] or status['activity']['in_flight'])
            if not busy:
                stable += 1
                if stable >= 2 or not options.wait: break
                time.sleep(5)
            else:
                stable = 0
                if not options.wait:
                    raise RuntimeError('Pre-existing OpenCode or Strata work is active; migration deferred')
                if not notified:
                    print(json.dumps({'state': 'waiting for existing OpenCode/Strata work; no interruption'}), flush=True)
                    notified = True
                time.sleep(30)
        if status.get('controller') == 1:
            print(json.dumps({'controller': 'already installed', 'changed': False}))
            return
        # Preserve complete original bytes and identity. No runtime/profile tree copy.
        receipt = ROOT / 'delivery-20261029/migration-before.json'
        if not receipt.exists():
            receipt.write_text(json.dumps({'status': status,
                'owner': json.loads((ROOT / 'runtime/owner.json').read_text('utf-8-sig'))}, indent=2))
        for name in ('engine.log', 'server.stdout.log', 'server.stderr.log'):
            source = ROOT / 'runtime' / name
            target = ROOT / 'delivery-20261029' / ('pre-controller-' + name)
            if source.is_file() and not target.exists():
                target.write_bytes(source.read_bytes())
        command = Path(__file__).with_name('strata-latest.ps1')
        subprocess.run(['powershell.exe', '-NoProfile', '-File', str(command), '-Action', 'Stop'], check=True)
        subprocess.run(['powershell.exe', '-NoProfile', '-File', str(command), '-Action', 'Serve'], check=True)
        after = request_json(origin, '/v1/status', key)
        if after.get('controller') != 1 or after['loaded']:
            raise RuntimeError('Controller did not confirm unloaded readiness')
        print(json.dumps({'controller': 'installed', 'loaded': False, 'models': list(catalog['models'])}))
    finally:
        key = None


if __name__ == '__main__': main()
