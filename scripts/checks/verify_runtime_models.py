"""Explicit real-model lifecycle qualification; never part of ordinary CPU checks."""
import argparse
import concurrent.futures
import http.client
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
from monitor_bootstrap import protected_key, request_json
from prepare_models import UNCENSORED, STANDARD, QWEN36, ROOT

ORIGIN = 'http://192.168.0.13:8082'
OUTPUT = ROOT / 'delivery-20261029'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tui-session', required=True, help='Owned, idle native qualification session to observe')
    options = parser.parse_args()
    key = protected_key()
    headers = {'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'}
    report = {'date': '2026-10-29', 'kind': 'functional, not a throughput benchmark',
              'events': [], 'samples': [], 'checks': {}}
    report['source_hashes'] = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (Path(__file__), Path(__file__).with_name('capture_opencode_tui.py'))}
    ending = threading.Event()
    observers = []
    receipt_lock = threading.Lock()

    def save():
        with receipt_lock:
            (OUTPUT / 'native-runtime-qualification.json').write_text(json.dumps(report, indent=2) + '\n')

    def api(path, body=None):
        if body is None: return request_json(ORIGIN, path, key)
        connection = http.client.HTTPConnection('192.168.0.13', 8082, timeout=600)
        try:
            connection.request('POST', path, json.dumps(body), headers)
            response = connection.getresponse()
            value = json.loads(response.read())
            if response.status != 200: raise RuntimeError(f'{path} HTTP{response.status}')
            return value
        finally: connection.close()

    def active():
        value = subprocess.run(['wsl.exe', '-d', 'kali-linux', '--cd', '/root', '--',
            '/root/.opencode/bin/opencode', 'api', 'GET', '/api/session/active'],
            capture_output=True, text=True, check=True, timeout=30)
        return json.loads(value.stdout)['data']

    def sample():
        while not ending.wait(.5):
            row = {'at': time.time(), 'engine_pids': [p.pid for p in psutil.process_iter(['name'])
                if (p.info['name'] or '').lower() == 'strata.exe'],
                'available_ram': psutil.virtual_memory().available}
            try:
                status = api('/v1/status')
                row.update({k: status.get(k) for k in ('model', 'loaded', 'transition', 'activity')})
                metric = api('/metrics')
                row['live'] = metric.get('live')
                row['hardware'] = metric.get('hardware')
            except Exception as error: row['error'] = type(error).__name__
            report['samples'].append(row)

    def event(name, **values):
        report['events'].append({'name': name, 'at': time.time(), **values})
        print(json.dumps(report['events'][-1]), flush=True)
        save()

    def load(model):
        event('load_requested', model=model)
        result = api('/v1/load', {'model': model})
        assert result.get('loaded') and result['model'] == model, result
        event('load_ready', model=model)
        return result

    def stream(cancel=False, first=None):
        connection = http.client.HTTPConnection('192.168.0.13', 8082, timeout=600)
        tokens, finish = [], []
        try:
            connection.request('POST', '/v1/chat/completions', json.dumps({'model': QWEN36,
                'messages': [{'role': 'user', 'content': 'Output integers1 through150, one per line. No prose.'}],
                'stream': True, 'max_tokens': 800, 'temperature': 0,
                'reasoning_effort': 'none', 'chat_template_kwargs': {'enable_thinking': False}}), headers)
            response = connection.getresponse()
            assert response.status == 200, response.status
            for line in response:
                if not line.startswith(b'data: ') or line.strip() == b'data: [DONE]': continue
                data = json.loads(line[6:])
                for choice in data.get('choices', []):
                    if choice.get('finish_reason'): finish.append(choice['finish_reason'])
                    text = choice.get('delta', {}).get('content')
                    if text:
                        tokens.append(text)
                        if len(tokens) == 1:
                            event('first_content', cancelled_trial=cancel)
                            if first: first.set()
                if cancel and len(tokens) >= 20:
                    event('client_cancel', content_chunks=len(tokens))
                    # Close the exact streaming socket, preserving other clients.
                    connection.sock.shutdown(2) if connection.sock else response.fp.raw._sock.shutdown(2)
                    response.close()
                    return
            assert finish == ['stop'], finish
            output = ''.join(tokens)
            numbers = [int(x) for x in re.findall(r'(?m)^\s*(\d+)\s*$', output)]
            assert numbers == list(range(1, 151)), output[:120]
            event('natural_stream_complete', finish=finish, numbers=len(numbers))
        finally: connection.close()

    poll = None
    owned_started = False
    try:
        status = api('/v1/status')
        if active() or status['activity']['in_flight']:
            raise RuntimeError('Active user work preserved; no functional requests sent')
        report['before'] = {k: status.get(k) for k in ('model', 'loaded', 'activity', 'idle_timeout_seconds')}
        age = time.time() - status['activity']['last_request_at']
        pids = [p.pid for p in psutil.process_iter(['name']) if (p.info['name'] or '').lower() == 'strata.exe']
        report['checks']['five_minute_idle_retirement'] = (True if not status['loaded'] and not pids
            and age >= 300 and status['idle_timeout_seconds'] == 300 else None)
        event('before_verified', idle_age_s=age, engine_pids=pids)
        poll = threading.Thread(target=sample, daemon=True); poll.start()
        for width in (120, 60):
            command = ['wsl.exe', '-d', 'kali-linux', '--cd', '/root', '--', 'python3', '-B',
                '/mnt/c/Users/james/OneDrive/Documents/ChatGPT/strata/scripts/checks/capture_opencode_tui.py',
                '--session', options.tui_session, '--width', str(width), '--duration', '850',
                '--name', 'live-generating', '--until-rate']
            observers.append(subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'}, creationflags=subprocess.CREATE_NO_WINDOW))
        owned_started = True
        load(QWEN36)
        stream()
        for observer in observers:
            stdout, stderr = observer.communicate(timeout=30)
            assert observer.returncode == 0, stderr.decode('utf-8', 'replace')[-400:]
            event('tui_observer_complete', result=stdout.decode('utf-8', 'replace').strip())
        for width in (120, 60):
            text = (OUTPUT / f'live-generating-{width}.txt').read_text()
            report['checks'][f'live_tui_{width}'] = bool(re.search(r'(?m)^\s*Strata · (?:Generating · )?\d+\.\d+ tok/s', text))
            assert report['checks'][f'live_tui_{width}'], text
        first = threading.Event()
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            generation = pool.submit(stream, True, first)
            assert first.wait(600), 'No first content from cancellation trial'
            standard = pool.submit(load, STANDARD)
            time.sleep(.2)
            uncensored = pool.submit(load, UNCENSORED)
            generation.result(timeout=30)
            standard.result(timeout=600)
            uncensored.result(timeout=600)
        ready = [e['model'] for e in report['events'] if e['name'] == 'load_ready']
        assert ready == [QWEN36, STANDARD, UNCENSORED], ready
        assert max(len(s['engine_pids']) for s in report['samples']) == 1
        assert any(s.get('activity', {}).get('in_flight', 0) >= 2 for s in report['samples'])
        report['checks'].update(single_engine_sampled=True, queued_switches=True,
            cancellation_released_queue=True, all_models_ready=True)
        report['status'] = 'passed'
    except Exception as error:
        report.update(status='failed', error=type(error).__name__ + ': ' + str(error))
        raise
    finally:
        for observer in observers:
            if observer.poll() is None:
                width = observer.args[observer.args.index('--width') + 1]
                owned = OUTPUT / f'live-generating-{width}.owner.json'
                # Linux start ticks and exact argv prove this helper, which closes
                # only its own read-only TUI child before exiting.
                cleanup_code = '''import json,os,signal,sys
from pathlib import Path
r=json.loads(Path(sys.argv[1]).read_text());p=Path('/proc')/str(r['pid'])
if p.exists():
 assert (p/'cmdline').read_bytes().decode().split('\\0')[:-1]==r['args']
 assert (p/'stat').read_text().split(') ',1)[1].split()[19]==r['start_ticks']
 os.kill(r['pid'],signal.SIGTERM)
'''
                if owned.is_file():
                    subprocess.run(['wsl.exe', '-d', 'kali-linux', '--cd', '/root', '--', 'python3', '-B',
                        '-c', cleanup_code, '/mnt/d/Codex/strata/delivery-20261029/' + owned.name],
                        check=True, timeout=15, capture_output=True)
                observer.communicate(timeout=20)
        ending.set()
        if poll: poll.join(timeout=12)
        if owned_started and not active():
            status = api('/v1/status')
            if not status['activity']['in_flight']:
                report['final_unload'] = api('/v1/unload', {})
                report['final_engine_pids'] = [p.pid for p in psutil.process_iter(['name'])
                    if (p.info['name'] or '').lower() == 'strata.exe']
        save()


if __name__ == '__main__': main()
