"""Read-only history adapters. Legacy migrations never define supported live models."""
from dataclasses import dataclass
from pathlib import Path
import re

from benchmark_datasets import read_json
from benchmark_registry import finite

LEDGERS=Path(r'D:\Codex\strata\model-setup\2026-11-09-agentic9b')
HISTORY_SOURCES={}


def register_history_source(source):
    if source.id in HISTORY_SOURCES: raise ValueError('History adapter already registered: '+source.id)
    HISTORY_SOURCES[source.id]=source


@dataclass(frozen=True)
class LedgerHistorySource:
    id: str
    model: str
    suite: str
    name: str
    root: Path
    files: tuple

    def load(self, root=None):
        root=Path(root) if root is not None else self.root;records={}
        for name,key in self.files:
            try:
                document=read_json(root/name,1024*1024)
                for row in document.get(key,[]):
                    run=row.get('run')
                    if not isinstance(run,str) or not re.fullmatch(r'[\w.\-]+',run):continue
                    complete=row.get('finish')=='stop'
                    passed=complete and row.get('correct') is True and row.get('guard_clean') is True
                    rate=finite(row.get('raw_engine_decode_tps',row.get('raw_tps')))
                    records[run]={'id':run,'model':self.model,'name':self.model,'suite':self.suite,
                        'suite_name':self.name,'created':run[:17],'historical':True,
                        'raw_tps':rate,'eligible_correct_tps':rate if passed else None,
                        'correct':passed,'accuracy':None,'status':'passed' if passed else 'failed' if complete else 'incomplete',
                        'ttft_seconds':finite(row.get('ttft_seconds')),'prefill_tps':finite(row.get('prefill_tps')),
                        'host_extrema':row.get('host_extrema') or {},
                        'qualification':'Unpaired pilot; raw decode includes reasoning; not a promoted profile',
                        'source':name,'history_source':self.id,
                        'configuration':{k:row.get(k) for k in ('engine','mtp','ubatch','reasoning_budget_tokens','budget') if k in row}}
            except (OSError,ValueError,KeyError,TypeError):continue
        return list(records.values())


# Isolated importer for already-existing evidence, not a model whitelist/default.
register_history_source(LedgerHistorySource('legacy-interval-ledgers','Ornith 1.5 9B · Q8_0',
    'ornith-interval-pilot','Saved interval coding pilots',LEDGERS,
    (('observed-pilot-ledger.json','pilot_results'),('lmstudio-parity-ledger.json','pilot_results'),
     ('draft-vocab-gpu-budget-v1/pilots-final-reconciliation.json','pilots'),
     ('draft-vocab-cpu-sampling-v1/isolation-final-reconciliation.json','attempts'))))


def historical_results(root=None):
    rows={}
    for source in HISTORY_SOURCES.values():
        for row in source.load(root):rows[(row['id'],row['model'])]=row
    return sorted(rows.values(),key=lambda row:row['id'],reverse=True)
