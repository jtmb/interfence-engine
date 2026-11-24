"""LM Studio adapter: preserve native model settings and never stop its process."""
import http.client
import json
import time


class LMStudioBackend:
    def __init__(self, cfg, owner=None):
        self.cfg = cfg
        self.owner = owner
        self.meter = None
        self.model = cfg['model_key']
        self.instance = None
        self.active = 0
        self.last = 0

    def request(self, method, path, body=None, headers=None, timeout=10):
        connection = http.client.HTTPConnection('127.0.0.1', self.cfg.get('port', 1234), timeout=timeout)
        outgoing = {k: v for k, v in (headers or {}).items()
                    if k.lower() not in ('authorization', 'host', 'content-length', 'connection')}
        # Deliberately do not forward the Strata credential to a different service.
        connection.request(method, path, body=body, headers=outgoing)
        connection.strata_socket = connection.sock
        return connection, connection.getresponse()

    def api(self, method, path, body=None):
        connection, response = self.request(method, path,
            json.dumps(body).encode() if body is not None else None,
            {'Content-Type': 'application/json'}, timeout=600 if method == 'POST' else 10)
        try:
            if response.status >= 400:
                raise RuntimeError(f'LM Studio API returned HTTP {response.status}; native credentials/settings preserved')
            return json.loads(response.read())
        finally: response.close(); connection.close()

    def instances(self):
        return [(model['key'], item['id']) for model in self.api('GET', '/api/v1/models')['models']
                if model['type'] == 'llm' for item in model.get('loaded_instances', [])]

    def status(self):
        loaded = self.instance is not None and (self.model, self.instance) in self.instances()
        return {'loaded': loaded, 'activity': {'in_flight': self.active, 'requests': 0, 'last_request_at': self.last}}

    def load(self):
        if self.status()['loaded']: return
        if self.instances():
            raise RuntimeError('An externally loaded LM Studio model is present; preserved. Unload it in LM Studio first.')
        # No override: LM Studio remains responsible for its saved load settings.
        result = self.api('POST', '/api/v1/models/load', {'model': self.model, 'echo_load_config': True})
        self.instance = result['instance_id']
        context = result.get('load_config', {}).get('context_length')
        if type(context) is int: self.cfg['max_context'] = context
        if not self.status()['loaded']: raise RuntimeError('LM Studio did not confirm model readiness')
        from lmstudio_meter import LMStudioMeter
        self.meter = LMStudioMeter(self.instance, self.cfg['tokenizer_sdk'], self.owner)

    def unload(self):
        if self.active: raise RuntimeError('LM Studio request is active; preserved')
        if self.instance is None: return
        if (self.model, self.instance) not in self.instances():
            self.instance = None
            if self.meter: self.meter.close(); self.meter = None
            return
        if self.meter:
            processing = self.meter.query({'action': 'status'})
            if processing.get('status') != 'idle' or processing.get('queued', 0):
                raise RuntimeError('LM Studio is busy or its activity is unknown; model preserved')
        # Native API refuses active predictions; never kill LM Studio or use --all.
        self.api('POST', '/api/v1/models/unload', {'instance_id': self.instance})
        if (self.model, self.instance) in self.instances():
            raise RuntimeError('LM Studio did not confirm unload; no replacement started')
        self.instance = None
        if self.meter: self.meter.close(); self.meter = None
        self.last = time.time()
