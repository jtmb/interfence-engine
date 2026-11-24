"""Observe engine token metadata without treating network chunks as tokens."""
import json
import math
import time


class GenerationMeter:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.reset()

    def reset(self):
        self.buffer = b''
        self.tokens = 0
        self.first_tokens = 0
        self.first_at = None
        self.rate = None
        self.updated = None
        self.generating = False

    def observe(self, chunk):
        self.buffer += chunk
        while b'\n' in self.buffer:
            line, self.buffer = self.buffer.split(b'\n', 1)
            if not line.startswith(b'data:'): continue
            try: self.event(json.loads(line[5:].strip()))
            except (ValueError, TypeError, AttributeError): pass
        if len(self.buffer) > 1024 * 1024: self.buffer = b''

    def event(self, event):
        now = self.clock()
        timing = event.get('timings') or {}
        rate = timing.get('predicted_per_second')
        # Native llama.cpp gives actual cumulative engine time and token counts.
        if type(rate) in (int, float) and math.isfinite(rate) and rate >= 0:
            self.rate, self.updated, self.generating = rate, now, True
            return
        stats = event.get('stats') or {}
        rate = stats.get('tokens_per_second')
        if type(rate) in (int, float) and math.isfinite(rate) and rate >= 0:
            self.rate, self.updated, self.generating = rate, now, True
            return
        count = 0
        for choice in event.get('choices', []):
            delta = choice.get('delta') or {}
            if any(delta.get(k) for k in ('content', 'reasoning_content', 'tool_calls')):
                self.generating = True
            logs = choice.get('logprobs') or {}
            # OpenAI logprobs contain one entry per accepted generated token,
            # including multiple tokens delivered together after MTP acceptance.
            for name in ('content', 'reasoning_content'):
                values = logs.get(name)
                if isinstance(values, list): count += len(values)
        cumulative = (event.get('usage') or {}).get('completion_tokens')
        if type(cumulative) is int and cumulative > self.tokens:
            count = cumulative - self.tokens
        if count:
            self.tokens += count
            if self.first_at is None:
                self.first_at, self.first_tokens = now, self.tokens
            elif now > self.first_at:
                self.rate = (self.tokens - self.first_tokens) / (now - self.first_at)
                self.updated = now

    def snapshot(self, active):
        fresh = self.updated is not None and self.clock() - self.updated <= 3.5
        return {'state': ('generating' if self.generating else 'reading') if active else 'idle',
                'tok_s': self.rate if active and fresh else None, 'queued': 0}
