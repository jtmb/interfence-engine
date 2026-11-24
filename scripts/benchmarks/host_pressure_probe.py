"""Finite Windows process/kernel/GPU metadata; no workload or memory mutations."""
import ctypes
import os
import time


def bucket(name):
    name=(name or '').casefold()
    return {'vmmemwsl':'wsl_vm','vmmem':'wsl_vm','chatgpt.exe':'chatgpt',
        'llama-server.exe':'model','opencode.exe':'opencode'}.get(name,'other')


def movement(previous,current):
    def key(row):return (row['pid'],row['created'])
    before={key(row):row for row in previous};after={key(row):row for row in current}
    if len(before)!=len(previous) or len(after)!=len(current):raise ValueError('Duplicate process identity')
    changes=[]
    for identity in before.keys()|after.keys():
        first=before.get(identity,{});last=after.get(identity,{})
        changes.append({'pid':identity[0],'created':identity[1],'bucket':(last or first)['bucket'],
            'private_delta_bytes':last.get('private_bytes',0)-first.get('private_bytes',0),
            'wset_delta_bytes':last.get('wset_bytes',0)-first.get('wset_bytes',0),
            'present_before':bool(first),'present_after':bool(last)})
    groups={}
    for row in current:
        total=groups.setdefault(row['bucket'],{'processes':0,'private_bytes':0,'wset_sum_bytes':0})
        total['processes']+=1;total['private_bytes']+=row['private_bytes'];total['wset_sum_bytes']+=row['wset_bytes']
    return {'buckets':groups,'observed_private_sum_bytes':sum(row['private_bytes'] for row in current),
        'largest_private_changes':sorted(changes,key=lambda row:abs(row['private_delta_bytes']),reverse=True)[:8],
        'largest_wset_changes':sorted(changes,key=lambda row:abs(row['wset_delta_bytes']),reverse=True)[:8],
        'caveat':'Non-atomic process accounting; RSS sums double-count shared pages. Never add private sums to GPU usage or call the residual a driver charge.'}


def process_rows():
    import psutil
    rows=[];unreadable=0
    for process in psutil.process_iter(['pid','name','create_time']):
        if len(rows)+unreadable>=2048:raise RuntimeError('Finite host-process bound exceeded')
        try:
            memory=process.memory_info();created=process.info['create_time']
            if created is None or not hasattr(memory,'private'):raise psutil.AccessDenied(process.pid)
            rows.append({'pid':process.pid,'created':created,'bucket':bucket(process.info['name']),
                'private_bytes':memory.private,'wset_bytes':memory.rss})
        except (psutil.AccessDenied,psutil.NoSuchProcess):unreadable+=1
    return rows,unreadable


class HostPressureProbe:
    def __init__(self):
        if os.name!='nt':raise OSError('Windows host metadata required')
        from windows_memory_census import PerformanceInformation,host_memory_sample
        self.performance=PerformanceInformation;self.host_memory_sample=host_memory_sample
        self.kernel=ctypes.WinDLL('kernel32',use_last_error=True)
        self.previous=[];self.samples=[];self.gpu=None;self.error=None;self.closed=False

    def attach_engine(self,identity,luid):
        if self.gpu is not None or self.closed:raise RuntimeError('Observer already attached or retired')
        from owned_gpu_budget import OwnedGpuBudget
        self.gpu=OwnedGpuBudget(identity,luid)

    def sample(self,phase,*,model_live=True):
        if self.closed or len(self.samples)>=640:raise RuntimeError('Finite host observer retired or exhausted')
        started=time.monotonic();rows,unreadable=process_rows();host=self.host_memory_sample(self.kernel)
        perf=self.performance();perf.cb=ctypes.sizeof(perf)
        if not self.kernel.K32GetPerformanceInfo(ctypes.byref(perf),perf.cb):raise OSError('Kernel memory metadata unavailable')
        value={'phase':phase,'at_epoch':time.time(),'host':host,'processes':movement(self.previous,rows),
            'unreadable_processes':unreadable,'kernel_paged_bytes':perf.KernelPaged*perf.PageSize,
            'kernel_nonpaged_bytes':perf.KernelNonpaged*perf.PageSize,'system_cache_bytes':perf.SystemCache*perf.PageSize}
        if self.gpu and model_live:
            try:
                value['owned_gpu']=self.gpu.sample()
                if any(value['owned_gpu'][group]['available'] is not True for group in ('local','nonlocal')):
                    raise RuntimeError('Owned GPU budget observation incomplete')
            except BaseException as error:
                self.error=type(error).__name__+': '+str(error);value['owned_gpu_error']=self.error
        value['query_seconds']=time.monotonic()-started;self.previous=rows;self.samples.append(value)
        return value

    def close(self):
        if self.gpu:self.gpu.close();self.gpu=None
        self.closed=True

    def result(self):
        return {'samples':self.samples,'error':self.error,'retired':self.closed,
            'instrumented_not_speed_qualification':True,'reads_page_contents':False,'memory_mutations':False}
