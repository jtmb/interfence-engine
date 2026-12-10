"""Bounded incremental observation: log growth alone must not eject a healthy model."""
from pathlib import Path


class NativeLogObserver:
    def __init__(self, paths, parse, *, budget=256*1024, tail_bytes=512*1024):
        self.paths = [Path(path) for path in paths]
        self.parse, self.budget, self.tail_bytes = parse, budget, tail_bytes
        self.offsets = {path:0 for path in self.paths}
        self.identities = {}
        self.partial = {path:'' for path in self.paths}
        self.tail = ''
        self.allocations = parse('')
        self._copied_mode_conflict = False
        self.backlog = 0
        self.bytes_read = 0

    def _merge_copied_confirmation(self, parsed):
        compatible_modes = (None, 'none', 'mmap_disabled_other_mode_unknown')
        # The summary gives the last mode. An earlier conflicting record still counts.
        self._copied_mode_conflict = parsed.get(
            'resolved_load_mode'
        ) not in compatible_modes or any(
            self.parse(line).get('resolved_load_mode') not in compatible_modes
            for line in parsed.get('load_mode_evidence') or ()
        )
        if self._copied_mode_conflict:
            self.allocations['copied_loader_confirmed'] = None
        elif parsed.get('copied_loader_confirmed') is True:
            self.allocations['copied_loader_confirmed'] = True

    def read(self):
        self.backlog = 0
        for path in self.paths:
            if not path.exists():
                if path in self.identities: raise RuntimeError('Observed native log disappeared')
                continue
            stat = path.stat(); identity = (stat.st_dev, stat.st_ino)
            if path.is_symlink() or self.identities.get(path,identity)!=identity or stat.st_size<self.offsets[path]:
                raise RuntimeError('Observed native log identity/size changed')
            self.identities[path] = identity
            with path.open('rb') as stream:
                stream.seek(self.offsets[path]); data = stream.read(self.budget)
            self.offsets[path] += len(data); self.bytes_read += len(data)
            self.backlog += max(0, stat.st_size-self.offsets[path])
            text = self.partial[path] + data.decode('utf-8',errors='replace')
            complete_end = text.rfind('\n') + 1
            parsed = self.parse(text)
            for key, value in parsed.items():
                if key == 'copied_loader_confirmed':
                    # A missing record leaves confirmation alone; only complete
                    # records can confirm or disqualify this load.
                    if (
                        complete_end
                        and not self._copied_mode_conflict
                        and (
                            value is True
                            or parsed.get('resolved_load_mode') is not None
                        )
                    ):
                        complete = (
                            parsed
                            if complete_end == len(text)
                            else self.parse(text[:complete_end])
                        )
                        self._merge_copied_confirmation(complete)
                elif isinstance(value,list):
                    previous = self.allocations.get(key) or []
                    self.allocations[key] = (previous + [item for item in value if item not in previous])[-64:] or None
                elif value is not None: self.allocations[key] = value
            self.partial[path] = text[complete_end:][-64*1024:]
            self.tail = (self.tail + data.decode('utf-8',errors='replace'))[-self.tail_bytes:]
        return self.tail

    def snapshot(self):
        return dict(mode='incremental', bytes_read=self.bytes_read, backlog_bytes=self.backlog,
            max_bytes_per_file_per_poll=self.budget, retained_tail_characters=len(self.tail),
            source_logs_preserved=True, log_size_alone_ejects_model=False)
