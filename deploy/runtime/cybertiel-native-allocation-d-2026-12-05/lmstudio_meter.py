"""Bounded live emitted-token counting with LM Studio's own loaded tokenizer."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import time
import queue
import threading

from generation_meter import GenerationMeter


class LMStudioMeter(GenerationMeter):
    def __init__(self, instance, sdk, owner):
        super().__init__()
        self.instance = instance
        self.text = ''
        self.sample_at = 0
        self.io_lock = threading.Lock()
        helper = Path(os.environ.get('HEY_DUMMY_SOURCE',Path(__file__).resolve().parents[2].parent/'strata'))/'plugins/lmstudio/tokenizer.js'
        self.process = subprocess.Popen([shutil.which('node'), str(helper), sdk],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, encoding='utf-8', bufsize=1, creationflags=subprocess.CREATE_NO_WINDOW)
        owner.attach(self.process)

    def reset(self):
        super().reset()
        self.text = ''
        self.sample_at = 0
        self.overflow = False

    def event(self, event):
        if self.overflow: return
        now = self.clock()
        for choice in event.get('choices', []):
            delta = choice.get('delta') or {}
            fragments = [delta.get('content'), delta.get('reasoning_content')]
            for call in delta.get('tool_calls') or []:
                function = call.get('function') or {}
                fragments.extend([function.get('name'), function.get('arguments')])
            for fragment in fragments:
                if isinstance(fragment, str) and fragment:
                    self.generating = True
                    if self.first_at is None: self.first_at = now
                    self.text += fragment
        # Bound output retained in memory. Stop reporting rather than inventing
        # a count after the bound; normal replies are far smaller than 2 MiB.
        if len(self.text) > 2 * 1024 * 1024:
            self.text = ''; self.rate = None; self.overflow = True; return
        if not self.text or now - self.sample_at < .75: return
        self.sample_at = now
        if self.process.poll() is not None: return
        value = self.query({'text': self.text})
        count = value.get('count')
        if type(count) is int and count > 0 and now > self.first_at:
            self.tokens = count
            self.rate = count/(now-self.first_at)
            self.updated = now

    def query(self, value):
        # One bounded request at a time, including the global-idle safety query.
        with self.io_lock:
            if self.process.poll() is not None: return {}
            try:
                self.process.stdin.write(json.dumps({'instance': self.instance, **value})+'\n')
                self.process.stdin.flush()
                result = queue.Queue(maxsize=1)
                reader = threading.Thread(target=lambda: result.put(self.process.stdout.readline()), daemon=True)
                reader.start()
                return json.loads(result.get(timeout=1))
            except (queue.Empty, ValueError, OSError):
                self.close()
                return {}

    def close(self):
        if self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=5)
        for pipe in (self.process.stdin, self.process.stdout):
            if pipe and not pipe.closed: pipe.close()
