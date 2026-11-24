"""Explicit real-model OpenCode read/unload check for the registered guarded Qwen.

Not an ordinary CPU test. Uses existing controller, native credentials and Kali
installation; never starts services, downloads assets or touches Strata/9B.
"""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import qwen36_allocation_guard as guard
from monitor_bootstrap import DEFAULT_PROFILE, origin_of, protected_key


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', choices=['qwen36-uncensored', 'qwen36-unsloth'], required=True)
    a = p.parse_args()
    fixture = guard.ROOT / 'opencode-registration-smoke'
    config = fixture / 'opencode.json'
    original_plugins = ['-opencode.goal', '-opencode.config.mcp']
    if json.loads(config.read_text()).get('plugins') not in (original_plugins, original_plugins + ['./goal-stub']):
        raise RuntimeError('Native goal and MCP startup must remain disabled in this owned fixture')
    if json.loads((fixture / 'owner.json').read_text()).get('owner') != 'Qwen36 local provider registration smoke':
        raise RuntimeError('Fixture ownership differs; preserved')
    key = protected_key()
    endpoint = urlsplit(origin_of(json.loads(DEFAULT_PROFILE.read_text('utf-8-sig'))))

    def api(method, path, payload=None, timeout=15):
        c = http.client.HTTPConnection(endpoint.hostname, endpoint.port, timeout=timeout)
        try:
            c.request(method, path, json.dumps(payload) if payload is not None else None,
                {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
            r = c.getresponse()
            value = json.loads(r.read())
            if r.status != 200:
                raise RuntimeError('Controller HTTP ' + str(r.status) + ': ' + str(value))
            return value
        finally:
            c.close()

    before = api('GET', '/v1/status')
    if before.get('loaded') or before.get('activity', {}).get('in_flight') or before.get('queued'):
        raise RuntimeError('Pre-existing model/work preserved; no integration action admitted')
    if subprocess.run(['wsl.exe', '-d', 'kali-linux', '-u', 'root', '--', 'pgrep', '-x', 'opencode'],
            capture_output=True, timeout=15).returncode != 1:
        raise RuntimeError('Native OpenCode workload exists or inventory unknown; preserved')
    # OpenCode2.2.2 calls the goal RPC after a tool even with the real plugin
    # disabled. Reuse the reviewed native fixtures' null-goal RPC pattern;
    # never activate or read the user's real goal storage for this check.
    plugin = fixture / 'goal-stub'
    plugin.mkdir(exist_ok=True)
    contract = Path(__file__).resolve().parents[3] / 'strata/plugins/hey-dummy/features/handoff/continuation.js'
    uri = 'file:///mnt/' + contract.drive[0].lower() + contract.as_posix()[2:]
    source = ("import {Plugin} from '@opencode/plugin';\nimport {goalRpc} from " + json.dumps(uri) + ";\n"
        "export default Plugin.define({id:'guarded-qwen-null-goal-fixture',async setup(ctx){\n"
        "const close=await ctx.rpc.register(goalRpc,{get:async()=>null});\n"
        "return async()=>{await close.dispose();};\n}});\n")
    for path, text in ((plugin / 'index.js', source), (plugin / 'package.json', '{"type":"module"}\n')):
        if path.exists():
            old = path.read_text()
            legacy = text.replace('return async()=>{await close.dispose();};', 'return {dispose:async()=>{await close?.();}};')
            if old == legacy and old != text:
                # Exact reproducible fixture source only; native processes were
                # checked absent above. Keep the lossless one-line recipe here.
                path.write_text(text)
            elif old != text:
                raise RuntimeError('Existing private goal stub differs; preserved')
        else:
            with path.open('x') as f: f.write(text)
    if json.loads(config.read_text())['plugins'] == original_plugins:
        raw = config.read_bytes()
        needle = b'"-opencode.config.mcp"'
        if raw.count(needle) != 1:
            raise RuntimeError('Fixture config splice unavailable; preserved')
        config.write_bytes(raw.replace(needle, needle + b', "./goal-stub"'))
    stamp = time.strftime('%Y-%m-%d_%H%M%S')
    receipt = guard.ROOT / (stamp + '_' + a.model + '-native-read-unload.json')
    token = 'HEY_DUMMY_READ_' + secrets.token_hex(12)
    marker = fixture / ('read-proof-' + a.model + '-' + stamp + '.txt')
    if marker.exists():
        raise RuntimeError('Existing marker is protected; no overwrite')
    with marker.open('x') as f:
        f.write(token + '\n')
    environment = os.environ.copy()
    for name in ('TMP', 'TEMP', 'TMPDIR'):
        environment.pop(name, None)
    workdir = '/mnt/d' + fixture.as_posix()[2:]
    command = ['wsl.exe', '-d', 'kali-linux', '-u', 'root', '--cd', workdir, '--',
        'env', '-u', 'TMP', '-u', 'TEMP', '-u', 'TMPDIR',
        'PATH=/root/.nvm/versions/node/v20.20.2/bin:/root/.opencode/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
        '/root/.opencode/bin/opencode', 'run', '--standalone', '--auto', '--format', 'json',
        '--model', 'llamacpp/' + a.model + '#fast', '--title', stamp + ' Guarded Qwen registration read check',
        'Use your actual read tool to read ' + marker.name + ' in the working directory. '
        'Then reply with exactly its value. Do not infer the contents, run shell commands or edit files.']
    record = {'model': 'llamacpp/' + a.model, 'before': before, 'command': command,
        'scope': 'Real native read and guarded unload only; not a performance or general quality acceptance',
        'marker_path': str(marker), 'marker_sha256': hashlib.sha256(marker.read_bytes()).hexdigest(),
        'real_native_goal_and_mcp_disabled': True, 'private_null_goal_rpc': True}
    result = None
    try:
        result = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
            errors='replace', env=environment, timeout=420)
        events = []
        for line in result.stdout.splitlines():
            try: events.append(json.loads(line))
            except ValueError: pass
        record.update(exit=result.returncode, events=events, stderr=result.stderr[-4000:])
        tool_parts = [e.get('part', {}) for e in events if e.get('type') == 'tool_use']
        record['completed_read'] = any(
            x.get('state', {}).get('status') == 'completed'
            and token in json.dumps(x.get('state', {}).get('output', '')) for x in tool_parts)
        record['reply_matches'] = any(e.get('type') == 'text'
            and e.get('part', {}).get('text', '').strip() == token for e in events)
        loaded = api('GET', '/v1/status')
        record['after_request'] = loaded
        if result.returncode or not record['completed_read'] or not record['reply_matches']:
            raise RuntimeError('Native read/reply proof did not pass; exact outcomes retained')
        if not loaded.get('loaded') or 'qwen' not in str(loaded.get('model', '')).lower():
            raise RuntimeError('Expected loaded Qwen identity not observed')
    except BaseException as error:
        record['error'] = str(error)
        raise
    finally:
        # Unknown native completion is never treated as permission to unload work.
        try:
            if result is not None:
                current = api('GET', '/v1/status')
                if current.get('activity', {}).get('in_flight') or current.get('queued'):
                    record['cleanup_refusal'] = 'Native/controller work still active; no unload or fixture deletion'
                elif current.get('model') not in (
                        'qwen3.6-35b-a3b-hauhaucs-q4km-llamacpp',
                        'qwen3.6-35b-a3b-unsloth-q4km-mtp-llamacpp'):
                    record['cleanup_refusal'] = 'Selected model changed outside fixture; preserved'
                else:
                    record['unload'] = api('POST', '/v1/unload', {}, timeout=60)
                    record['after_unload'] = api('GET', '/v1/status')
                    record['guard_marker_retired'] = not (guard.ROOT / 'qwen-managed-admission.json').exists()
                    record['owned_backend_listener_retired'] = not any(
                        x.laddr and x.laddr.port == 19082 and x.status == 'LISTEN'
                        for x in guard.psutil.net_connections(kind='tcp'))
                    record['guard_identity_retired'] = record['after_unload'].get('load_memory_guard', {}).get('retired') is True
        except BaseException as error:
            record['cleanup_refusal'] = 'Cleanup evidence unavailable; preserved: ' + str(error)
        receipt.write_text(json.dumps(record, indent=2) + '\n')
        print(json.dumps({k: record.get(k) for k in ('model', 'exit', 'completed_read',
            'reply_matches', 'guard_marker_retired', 'owned_backend_listener_retired', 'error', 'cleanup_refusal')}
            | {'receipt': str(receipt)}, indent=2), flush=True)
    if record.get('cleanup_refusal') or not all(record.get(k) for k in (
            'completed_read', 'reply_matches', 'guard_marker_retired', 'owned_backend_listener_retired', 'guard_identity_retired')):
        raise RuntimeError('Integration or exact retirement check remains open')


if __name__ == '__main__':
    main()
