"""Bounded Windows snapshot thread-PC metadata for one exclusively owned engine.

Windows briefly captures thread contexts; no VA clone, target data-page reads,
explicit suspension, priority/policy changes, profiling privilege or GPU work.
"""
import ctypes
import threading
import time

from owned_fault_watch import RegionIndex
from windows_memory_census import WindowsMemoryCensus


class FileTime(ctypes.Structure):
    _fields_=[('low',ctypes.c_uint32),('high',ctypes.c_uint32)]

    def ticks(self):return (self.high<<32)|self.low


class ThreadEntry(ctypes.Structure):
    _fields_=[('exit_status',ctypes.c_uint32),('teb',ctypes.c_void_p),('process_id',ctypes.c_uint32),
        ('thread_id',ctypes.c_uint32),('affinity',ctypes.c_size_t),('priority',ctypes.c_int32),('base_priority',ctypes.c_int32),
        ('last_argument',ctypes.c_void_p),('last_syscall',ctypes.c_uint16),('created',FileTime),('exited',FileTime),
        ('kernel',FileTime),('user',FileTime),('start_address',ctypes.c_void_p),('captured',FileTime),
        ('flags',ctypes.c_uint32),('suspend_count',ctypes.c_uint16),('context_bytes',ctypes.c_uint16),('context',ctypes.c_void_p)]


def decode_entry(entry,pid):
    if entry.process_id!=pid:raise ValueError('Snapshot thread belongs to another process')
    if entry.flags&1:return None
    if not entry.context or not 256<=entry.context_bytes<=4096:raise ValueError('Missing or unsupported AMD64 context')
    # CONTEXT_CONTROL in the installed AMD64 SDK: flags at48 and Rip at248.
    flags=ctypes.c_uint32.from_address(entry.context+48).value
    if flags&0x100001!=0x100001:raise ValueError('Snapshot lacks AMD64 control context')
    return {'thread_id':entry.thread_id,'thread_created_ticks':entry.created.ticks(),
        'pc':ctypes.c_uint64.from_address(entry.context+248).value,
        'user_ticks':entry.user.ticks(),'system_ticks':entry.kernel.ticks(),
        'last_syscall_number':entry.last_syscall,'priority':entry.priority,'base_priority':entry.base_priority,
        'suspend_count_metadata':entry.suspend_count}


class ThreadPcProbe:
    maximum_seconds=8.
    maximum_samples=80
    maximum_threads=256

    def __init__(self,identity):
        self.identity=identity;self.reader=None;self.handle=None;self.frames=[];self.error=None
        self.worker=None;self.done=threading.Event();self.started=None
        try:
            if ctypes.sizeof(ctypes.c_void_p)!=8 or ctypes.sizeof(ThreadEntry)!=120 or ThreadEntry.created.offset!=52:
                raise RuntimeError('Installed AMD64 snapshot ABI required')
            self.reader=WindowsMemoryCensus(identity);self.kernel=self.reader.kernel
            self.kernel.PssCaptureSnapshot.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_uint32,ctypes.POINTER(ctypes.c_void_p)]
            self.kernel.PssCaptureSnapshot.restype=ctypes.c_uint32
            self.kernel.PssWalkMarkerCreate.argtypes=[ctypes.c_void_p,ctypes.POINTER(ctypes.c_void_p)]
            self.kernel.PssWalkMarkerCreate.restype=ctypes.c_uint32
            self.kernel.PssWalkSnapshot.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_uint32]
            self.kernel.PssWalkSnapshot.restype=ctypes.c_uint32
            self.kernel.PssWalkMarkerFree.argtypes=[ctypes.c_void_p];self.kernel.PssWalkMarkerFree.restype=ctypes.c_uint32
            self.kernel.PssFreeSnapshot.argtypes=[ctypes.c_void_p,ctypes.c_void_p];self.kernel.PssFreeSnapshot.restype=ctypes.c_uint32
            self.kernel.GetCurrentProcess.restype=ctypes.c_void_p
            self.reader.verify()
            self.handle=self.kernel.OpenProcess(0x400|0x10|0x40,False,identity['pid'])
            if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
            snapshot=self.reader.snapshot(maximum_seconds=5)
            self.regions=RegionIndex(snapshot)
        except BaseException:
            self.close();raise

    def capture(self):
        self.reader.verify();snapshot=ctypes.c_void_p();marker=ctypes.c_void_p();started=time.monotonic();clock=time.perf_counter()
        status=self.kernel.PssCaptureSnapshot(self.handle,0x80|0x100,0x100001,ctypes.byref(snapshot))
        if status:raise ctypes.WinError(status)
        rows=[];entries_seen=0
        try:
            status=self.kernel.PssWalkMarkerCreate(None,ctypes.byref(marker))
            if status:raise ctypes.WinError(status)
            while True:
                entry=ThreadEntry();status=self.kernel.PssWalkSnapshot(snapshot,3,marker,ctypes.byref(entry),ctypes.sizeof(entry))
                if status==259:break
                if status:raise ctypes.WinError(status)
                entries_seen+=1
                if entries_seen>self.maximum_threads:raise RuntimeError('Native thread metadata bound exceeded')
                row=decode_entry(entry,self.identity['pid'])
                if row is None:continue
                base,region_type,module=self.regions.lookup(row['pc'])
                row.update(module=module,module_offset=(row['pc']-base) if base is not None else None,region_type=region_type)
                rows.append(row)
            self.reader.verify()
            if not rows:raise RuntimeError('No complete owned thread contexts')
            return {'at':started,'capture_seconds':time.perf_counter()-clock,'threads':rows}
        finally:
            if marker:
                status=self.kernel.PssWalkMarkerFree(marker)
                if status:self.error='Snapshot marker retirement failed: '+str(status)
            # PSS descriptors live in the capturing process, not the target.
            status=self.kernel.PssFreeSnapshot(self.kernel.GetCurrentProcess(),snapshot)
            if status:self.error='Snapshot retirement failed: '+str(status)

    def start(self):
        if self.worker:raise RuntimeError('One thread-PC window per fresh engine')
        self.worker=threading.Thread(target=self.collect,name='owned-thread-pc-probe',daemon=True);self.worker.start()

    def collect(self):
        self.started=time.monotonic()
        try:
            while not self.done.is_set() and time.monotonic()-self.started<self.maximum_seconds and len(self.frames)<self.maximum_samples:
                self.frames.append(self.capture())
                if self.error:break
                self.done.wait(.1)
        except BaseException as error:self.error=type(error).__name__+': '+str(error)

    def close(self):
        self.done.set()
        if self.worker:self.worker.join(timeout=10)
        if self.worker and self.worker.is_alive():raise RuntimeError('Owned thread-PC collector did not retire')
        if self.handle:self.kernel.CloseHandle(self.handle);self.handle=None
        if self.reader:self.reader.close()

    def result(self):
        return {'identity':self.identity,'frames':self.frames,'error':self.error,
            'worker_retired':self.worker is None or not self.worker.is_alive(),
            'scope':'Bounded PSS thread-control metadata, temporary OS context capture; no target data pages or virtual-address clone.',
            'limitations':'Sampled PCs include waiting threads, not CPU-weighted stacks. CPU ticks are per-thread counters, not attribution of all interval CPU to the sampled instruction. Region attribution is a non-atomic start snapshot; unknowns stay unknown.',
            'capture_flags':0x180,'context_flags':0x100001,'maximum_samples':self.maximum_samples,
            'maximum_seconds':self.maximum_seconds,'explicit_suspend_or_policy_changes':False}
