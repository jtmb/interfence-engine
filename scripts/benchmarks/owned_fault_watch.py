"""Bounded working-set fault provenance for an exclusively owned test process.

Enables Windows bookkeeping until that test process retires. Never reads page
contents, suspends threads, changes limits or distinguishes hard from soft faults.
"""
from bisect import bisect_right
from collections import Counter
import ctypes
import math
import threading
import time

from windows_memory_census import TYPES,WindowsMemoryCensus


class WatchEntry(ctypes.Structure):
    _fields_=[('pc',ctypes.c_void_p),('va',ctypes.c_void_p),
        ('thread_id',ctypes.c_size_t),('reserved_flags',ctypes.c_size_t)]


def decode_records(values):
    records=[]
    for row in values:
        if not row.pc:return records,row.va or 0
        records.append((row.pc,row.va or 0,row.thread_id))
    raise ValueError('Working-set records lack the documented terminal marker')


class RegionIndex:
    def __init__(self,snapshot):
        if not snapshot['complete']:raise ValueError('Complete bounded region metadata required')
        self.rows=sorted((region['address'],region['address']+region['bytes'],
            group['allocation_base'],TYPES.get(region['type'],'unknown'),
            (group.get('mapped_file') or {}).get('name'))
            for group in snapshot['allocations'] for region in group['regions'])
        self.starts=[row[0] for row in self.rows]

    def lookup(self,address):
        index=bisect_right(self.starts,address)-1
        if index<0 or address>=self.rows[index][1]:return (None,'not_in_start_snapshot',None)
        row=self.rows[index];return (row[2],row[3],row[4])


class FaultWatch:
    def __init__(self,identity,*,seconds=8):
        if type(seconds) not in (int,float) or not math.isfinite(seconds) or not 0<seconds<=8:
            raise ValueError('Fault provenance needs a finite at-most-eight-second window')
        self.identity=identity;self.seconds=seconds;self.reader=None;self.worker=None
        self.stop=threading.Event();self.error=None;self.groups=Counter();self.threads=Counter()
        self.total=0;self.lost=0;self.polls=0;self.query_seconds=0;self.started=None;self.finished=None
        self.enabled=False;self.counters_before=None;self.counters_after=None

    def start(self):
        try:
            self.reader=WindowsMemoryCensus(self.identity)
            snapshot=self.reader.snapshot(maximum_seconds=5)
            self.index=RegionIndex(snapshot);self.census_seconds=snapshot['elapsed_seconds']
            api=self.reader.psapi
            api.InitializeProcessForWsWatch.argtypes=[ctypes.c_void_p]
            api.InitializeProcessForWsWatch.restype=ctypes.c_int
            api.GetWsChangesEx.argtypes=[ctypes.c_void_p,ctypes.c_void_p,ctypes.POINTER(ctypes.c_uint32)]
            api.GetWsChangesEx.restype=ctypes.c_int
            self.counters_before=self.reader.verify().memory_info()._asdict()
            # Enabling bookkeeping needs SET_INFORMATION on current Windows;
            # keep that handle separate from the read-only census handle.
            handle=self.reader.kernel.OpenProcess(0x600,False,self.identity['pid'])
            if not handle:raise ctypes.WinError(ctypes.get_last_error())
            try:
                self.reader.verify()
                created=ctypes.c_uint64();exited=ctypes.c_uint64();kernel=ctypes.c_uint64();user=ctypes.c_uint64()
                if not self.reader.kernel.GetProcessTimes(handle,ctypes.byref(created),ctypes.byref(exited),ctypes.byref(kernel),ctypes.byref(user)):
                    raise ctypes.WinError(ctypes.get_last_error())
                if exited.value or abs(created.value/10**7-11644473600-self.identity['created'])>.001:
                    raise RuntimeError('Fault-watch enable handle identity differs')
                if not api.InitializeProcessForWsWatch(handle):raise ctypes.WinError(ctypes.get_last_error())
            finally:self.reader.kernel.CloseHandle(handle)
            self.enabled=True;self.started=time.monotonic()
            self.worker=threading.Thread(target=self.collect,name='owned-fault-watch',daemon=True);self.worker.start()
        except BaseException:
            self.close();raise

    def collect(self):
        try:
            values=(WatchEntry*8192)()
            while not self.stop.is_set() and time.monotonic()-self.started<self.seconds:
                self.reader.verify();size=ctypes.c_uint32(ctypes.sizeof(values));began=time.monotonic()
                success=self.reader.psapi.GetWsChangesEx(self.reader.handle,values,ctypes.byref(size))
                error=ctypes.get_last_error() if not success else 0
                self.query_seconds+=time.monotonic()-began;self.polls+=1
                if not success:
                    if error in (232,259):self.stop.wait(.05);continue
                    raise OSError(error,'Bounded GetWsChangesEx query failed; no unbounded buffer growth')
                records,lost=decode_records(values);self.lost+=lost
                for pc,va,thread in records:
                    self.total+=1
                    if self.total>200000:raise RuntimeError('Fault-record count bound reached')
                    owner,kind,path=self.index.lookup(pc);base,target_kind,target_path=self.index.lookup(va)
                    key=(path,pc-owner if owner is not None else None,base,target_kind,target_path)
                    if key not in self.groups and len(self.groups)>=128:key=(None,None,None,'other_bounded_groups',None)
                    self.groups[key]+=1
                    if thread not in self.threads and len(self.threads)>=128:thread=0
                    self.threads[thread]+=1
                self.stop.wait(.05)
            self.counters_after=self.reader.verify().memory_info()._asdict()
        except BaseException as error:self.error=type(error).__name__+': '+str(error)
        finally:self.finished=time.monotonic()

    def close(self):
        self.stop.set()
        if self.worker:self.worker.join(timeout=3)
        if self.worker and self.worker.is_alive():raise RuntimeError('Owned fault-watch thread did not retire')
        if self.reader:self.reader.close()

    def result(self):
        return {'scope':'Working-set additions with faulting PC and address, attributed to non-atomic start-of-window region metadata only',
            'identity':self.identity,'enabled_kernel_watch_until_test_process_retirement':self.enabled,
            'enable_handle_access_mask':0x600,'query_handle_access_mask':0x410,'privileges_or_acl_changed':False,
            'started_monotonic':self.started,'finished_monotonic':self.finished,'maximum_seconds':self.seconds,
            'records_observed':self.total,'records_reported_lost':self.lost,'polls':self.polls,
            'query_seconds':self.query_seconds,'region_census_seconds':getattr(self,'census_seconds',None),
            'counters_before':self.counters_before,'counters_after':self.counters_after,
            'groups':[{'fault_pc_module':key[0],'fault_pc_module_offset':key[1],
                'target_allocation_base':key[2],'target_region_type':key[3],'target_mapped_file':key[4],'records':count}
                for key,count in self.groups.most_common()],
            'thread_counts':dict(self.threads),'error':self.error,
            'worker_retired':self.worker is None or not self.worker.is_alive(),
            'target_page_contents_read_or_changed':False,'target_limits_changed':False,
            'limitations':'Not a stack trace, complete fault census, hard/soft classification or causal timing proof. New/reused mappings can invalidate start-snapshot attribution. Diagnostic bookkeeping affects timing; no speed claim.'}
