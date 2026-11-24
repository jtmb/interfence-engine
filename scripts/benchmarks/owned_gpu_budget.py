"""Read-only WDDM process/local-memory accounting; never a residency actuator."""
import ctypes
import os
import time

from windows_memory_census import WindowsMemoryCensus


class Luid(ctypes.Structure):
    _fields_=[('low',ctypes.c_uint32),('high',ctypes.c_int32)]


class OpenAdapter(ctypes.Structure):
    _fields_=[('luid',Luid),('adapter',ctypes.c_uint32)]


class MemoryInfo(ctypes.Structure):
    _fields_=[('process',ctypes.c_void_p),('adapter',ctypes.c_uint32),('group',ctypes.c_uint32),
        ('budget',ctypes.c_uint64),('usage',ctypes.c_uint64),('reservation',ctypes.c_uint64),
        ('available_reservation',ctypes.c_uint64),('physical_adapter',ctypes.c_uint32)]


def checked_binding(luid,physical_adapter):
    if (not isinstance(luid,tuple) or len(luid)!=2 or any(type(n) is not int for n in luid) or
            not -(2**31)<=luid[0]<2**31 or not 0<=luid[1]<2**32 or luid==(0,0) or
            type(physical_adapter) is not int or not 0<=physical_adapter<32):
        raise ValueError('Explicit adapter LUID/high-low and physical adapter index required')
    return luid,physical_adapter


class WindowsGpuBudgetAPI:
    def __init__(self,identity,luid,physical_adapter):
        if os.name!='nt' or ctypes.sizeof(ctypes.c_void_p)!=8:
            raise OSError('Windows AMD64 memory-budget query required')
        if ctypes.sizeof(MemoryInfo)!=56 or MemoryInfo.budget.offset!=16 or MemoryInfo.physical_adapter.offset!=48:
            raise OSError('Unsupported native memory-budget ABI')
        self.reader=None;self.adapter=0;self.physical_adapter=physical_adapter
        try:
            self.reader=WindowsMemoryCensus(identity)
            self.gdi=ctypes.WinDLL('gdi32',use_last_error=True)
            self.gdi.D3DKMTOpenAdapterFromLuid.argtypes=[ctypes.POINTER(OpenAdapter)]
            self.gdi.D3DKMTOpenAdapterFromLuid.restype=ctypes.c_int32
            self.gdi.D3DKMTQueryVideoMemoryInfo.argtypes=[ctypes.POINTER(MemoryInfo)]
            self.gdi.D3DKMTQueryVideoMemoryInfo.restype=ctypes.c_int32
            self.gdi.D3DKMTCloseAdapter.argtypes=[ctypes.POINTER(ctypes.c_uint32)]
            self.gdi.D3DKMTCloseAdapter.restype=ctypes.c_int32
            request=OpenAdapter(Luid(luid[1],luid[0]),0)
            status=self.gdi.D3DKMTOpenAdapterFromLuid(ctypes.byref(request))
            if status or not request.adapter:raise OSError('Adapter open failed: '+hex(status&0xffffffff))
            self.adapter=request.adapter
        except BaseException:
            self.close();raise

    def verify(self):self.reader.verify()

    def query(self,group):
        request=MemoryInfo(self.reader.handle,self.adapter,group,0,0,0,0,self.physical_adapter)
        status=self.gdi.D3DKMTQueryVideoMemoryInfo(ctypes.byref(request))
        if status:return {'available':False,'ntstatus':hex(status&0xffffffff)}
        return {'available':True,'budget_bytes':request.budget,'current_usage_bytes':request.usage,
            'current_reservation_bytes':request.reservation,'available_for_reservation_bytes':request.available_reservation}

    def close(self):
        status=0
        try:
            if self.adapter:
                adapter=ctypes.c_uint32(self.adapter)
                status=self.gdi.D3DKMTCloseAdapter(ctypes.byref(adapter));self.adapter=0
        finally:
            if self.reader:self.reader.close();self.reader=None
        if status:raise OSError('Adapter handle retirement failed: '+hex(status&0xffffffff))


class OwnedGpuBudget:
    maximum_samples=3600

    def __init__(self,identity,luid,*,physical_adapter=0,api_factory=WindowsGpuBudgetAPI):
        self.luid,self.physical_adapter=checked_binding(luid,physical_adapter)
        self.identity=dict(identity);self.samples=0;self.api=None
        try:
            self.api=api_factory(self.identity,self.luid,self.physical_adapter);self.api.verify()
        except BaseException:
            self.close();raise

    def sample(self):
        if self.api is None:raise RuntimeError('Memory-budget observer is retired')
        if self.samples>=self.maximum_samples:raise RuntimeError('Memory-budget sample bound exceeded')
        self.api.verify();started=time.monotonic();clock=time.perf_counter()
        local=self.api.query(0);nonlocal_memory=self.api.query(1);self.api.verify();self.samples+=1
        return {'at':started,'query_seconds':time.perf_counter()-clock,'identity':self.identity,
            'adapter_luid_high_low':self.luid,'physical_adapter_index':self.physical_adapter,
            'local':local,'nonlocal':nonlocal_memory,
            'scope':'Exact-process WDDM segment-group budget/usage counters, not allocation/page identities or GPU compute.',
            'limitations':'Caller must bind this LUID to the actual native device. Usage is not proof that specific model pages migrated or remained resident. Local/nonlocal queries are not atomic; do not add them to process private commitment.'}

    def close(self):
        api,self.api=self.api,None
        if api:api.close()
