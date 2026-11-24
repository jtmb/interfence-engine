"""Read-only phase diagnostics for an exactly owned mapped engine.

Queries residency metadata for sampled explicitly CPU-placed GGUF tensor pages.
Never reads target page contents, prefetches, trims, changes limits or loads a GPU.
"""
import ctypes
import math
import os
from pathlib import Path,PureWindowsPath
import re
import threading
import time

from windows_memory_census import COMMIT,MAPPED,WindowsMemoryCensus,host_memory_sample


class WorkingSetEntry(ctypes.Structure):
    _fields_=[('address',ctypes.c_void_p),('flags',ctypes.c_size_t)]


def cpu_ranges(header,argv):
    patterns=[]
    for index,value in enumerate(argv[:-1]):
        if value=='--override-tensor':
            pattern,separator,placement=argv[index+1].rpartition('=')
            if separator and placement=='CPU':patterns.append(re.compile(pattern))
    if not patterns:raise ValueError('No explicit CPU tensor-placement metadata')
    alignment=header['metadata'].get('general.alignment',32)
    if type(alignment) is not int or alignment<1 or alignment>2**20 or alignment&(alignment-1):
        raise ValueError('Invalid GGUF alignment')
    start=(header['header_end']+alignment-1)//alignment*alignment
    tensors=sorted(header['tensors'],key=lambda row:row['offset']);ranges=[]
    for index,tensor in enumerate(tensors):
        if not any(pattern.fullmatch(tensor['name']) for pattern in patterns):continue
        end=start+tensors[index+1]['offset'] if index+1<len(tensors) else header['artifact_bytes']
        first=start+tensor['offset']
        if not 0<=first<end<=header['artifact_bytes']:raise ValueError('Invalid CPU tensor extent')
        ranges.append({'name':tensor['name'],'offset':first,'bytes':end-first})
    if not ranges:raise ValueError('Explicit CPU patterns matched no GGUF tensors')
    return ranges


def sample_addresses(base,ranges,*,page_size=4096,maximum_pages=4096):
    if type(maximum_pages) is not int or not 1<=maximum_pages<=4096:raise ValueError('Residency sample must be bounded')
    if type(page_size) is not int or page_size<1 or page_size&(page_size-1):raise ValueError('Invalid CPU page size')
    # Uniform samples over each declared range, deduplicating shared boundary pages.
    total=sum(math.ceil(row['bytes']/page_size) for row in ranges)
    stride=max(page_size,math.ceil(total/maximum_pages)*page_size)
    pages=set()
    for row in ranges:
        first=(base+row['offset']+page_size-1)//page_size*page_size;end=base+row['offset']+row['bytes']
        pages.update(range(first,end-page_size+1,stride))
    ordered=sorted(pages)
    if len(ordered)>maximum_pages:
        ordered=[ordered[i*(len(ordered)-1)//(maximum_pages-1)] for i in range(maximum_pages)] if maximum_pages>1 else ordered[:1]
    if not ordered:raise ValueError('No complete CPU-tensor pages available to sample')
    return ordered


class PhaseProbe:
    def __init__(self,identity,model_path,artifact_bytes,ranges,*,watch_faults=False,watch_threads=False,gpu_luid=None):
        self.identity=identity;self.reader=None;self.frames=[];self.samples=[];self.error=None
        self.watch_faults=watch_faults;self.fault_watch=None
        self.watch_threads=watch_threads;self.thread_probe=None
        self.gpu_budget=None;self.gpu_samples=[];self.last_gpu_sample=None
        self.done=threading.Event();self.worker=None
        try:
            self.reader=WindowsMemoryCensus(identity);reader=self.reader
            if gpu_luid is not None:
                from owned_gpu_budget import OwnedGpuBudget
                self.gpu_budget=OwnedGpuBudget(identity,gpu_luid)
            if self.watch_threads:
                from owned_thread_pc_probe import ThreadPcProbe
                self.thread_probe=ThreadPcProbe(identity)
            drive=PureWindowsPath(model_path).drive
            name=ctypes.create_unicode_buffer(2048)
            reader.kernel.QueryDosDeviceW.argtypes=[ctypes.c_wchar_p,ctypes.c_wchar_p,ctypes.c_uint32]
            if not drive or not reader.kernel.QueryDosDeviceW(drive,name,len(name)):raise OSError('Model drive mapping unavailable')
            expected=(name.value+str(PureWindowsPath(model_path))[len(drive):]).casefold()
            census=reader.snapshot(maximum_seconds=5)
            if not census['complete']:raise RuntimeError('Bounded model-view discovery incomplete')
            views=[]
            for allocation in census['allocations']:
                mapped=allocation.get('mapped_file') or {}
                if mapped.get('truncated') or (mapped.get('name') or '').casefold()!=expected:continue
                committed=[r for r in allocation['regions'] if r['state']==COMMIT and r['type']==MAPPED]
                if sum(r['bytes'] for r in committed)>=artifact_bytes:views.append(allocation['allocation_base'])
            if len(views)!=1:raise RuntimeError('One complete model file view required; partial views are not guessed')
            self.addresses=sample_addresses(views[0],ranges)
            self.selection={'cpu_tensor_count':len(ranges),'cpu_tensor_extent_bytes_including_alignment':sum(r['bytes'] for r in ranges),
                'sampled_pages':len(self.addresses),'page_bytes':4096,'view_discovery_seconds':census['elapsed_seconds'],
                'scope':'Uniform sampled page metadata only; not a complete resident-byte census or proof of physical GPU residency.'}
            reader.psapi.QueryWorkingSetEx.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint32]
            reader.psapi.QueryWorkingSetEx.restype=ctypes.c_int
            self.worker=threading.Thread(target=self.collect,name='owned-phase-probe',daemon=True);self.worker.start()
        except BaseException:
            self.close();raise

    def memory(self):
        process=self.reader.verify()
        return {'at':time.monotonic(),'cpu':process.cpu_times()._asdict(),'process_memory':process.memory_info()._asdict(),
            'io':process.io_counters()._asdict(),'host':host_memory_sample(self.reader.kernel)}

    def observe(self,phase):
        if self.error:return
        try:
            row=self.memory();values=(WorkingSetEntry*len(self.addresses))()
            for value,address in zip(values,self.addresses):value.address=address
            started=time.monotonic()
            if not self.reader.psapi.QueryWorkingSetEx(self.reader.handle,values,ctypes.sizeof(values)):
                raise ctypes.WinError(ctypes.get_last_error())
            self.reader.verify()
            row.update(phase=phase,residency_query_seconds=time.monotonic()-started,
                sampled_pages=len(values),valid_sampled_pages=sum(bool(x.flags&1) for x in values))
            self.frames.append(row)
            if phase=='first_token' and self.watch_faults:
                from owned_fault_watch import FaultWatch
                self.fault_watch=FaultWatch(self.identity);self.fault_watch.start()
            if phase=='first_token' and self.thread_probe:self.thread_probe.start()
        except BaseException as error:self.error=type(error).__name__+': '+str(error)

    def collect(self):
        try:
            while not self.done.is_set():
                if len(self.samples)>=3600:raise RuntimeError('Bounded phase diagnostic sample count exceeded')
                self.samples.append(self.memory())
                now=time.monotonic()
                if self.gpu_budget and (self.last_gpu_sample is None or now-self.last_gpu_sample>=1):
                    if len(self.gpu_samples)>=900:raise RuntimeError('Bounded GPU-budget sample count exceeded')
                    frame=self.gpu_budget.sample()
                    if any(frame[group].get('available') is not True for group in ('local','nonlocal')):
                        raise RuntimeError('Native process GPU-budget query failed')
                    self.gpu_samples.append(frame);self.last_gpu_sample=now
                self.done.wait(.25)
        except BaseException as error:self.error=type(error).__name__+': '+str(error)

    def close(self):
        self.done.set()
        if self.fault_watch:self.fault_watch.close()
        if self.thread_probe:self.thread_probe.close()
        if self.worker:self.worker.join(timeout=3)
        if self.worker and self.worker.is_alive():raise RuntimeError('Owned phase diagnostic thread did not retire')
        if self.gpu_budget:self.gpu_budget.close()
        if self.gpu_budget and not self.error and (not self.gpu_samples or
                not any(row['local']['current_usage_bytes']>0 for row in self.gpu_samples)):
            self.error='No loaded-engine GPU usage observed for the explicit adapter binding'
        if self.reader:self.reader.close()

    def result(self):
        faults=self.fault_watch.result() if self.fault_watch else None
        threads=self.thread_probe.result() if self.thread_probe else None
        return {'identity':self.identity,'selection':self.selection,'frames':self.frames,'samples':self.samples,
            'error':self.error or (faults or {}).get('error') or (threads or {}).get('error'),'fault_provenance':faults,
            'thread_pc_observation':threads,
            'gpu_budget_samples':self.gpu_samples,
            'reads_target_page_contents':False,'target_memory_mutations':False,'instrumented_not_speed_qualification':True,
            'worker_retired':self.worker is None or not self.worker.is_alive()}
