"""ABI, exact ownership and unknown-result checks; no graphics context or model."""
import ctypes
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from owned_gpu_budget import Luid,OpenAdapter,MemoryInfo,OwnedGpuBudget,checked_binding


class FakeAPI:
    def __init__(self,identity,luid,index):
        self.identity=identity;self.luid=luid;self.index=index;self.verified=0;self.closed=False;self.calls=[]
        self.changed=False

    def verify(self):
        self.verified+=1
        if self.changed:raise RuntimeError('Owned process identity changed')

    def query(self,group):
        self.calls.append(group)
        return {'available':False,'ntstatus':'0xc0000001'} if group else {'available':True,'current_usage_bytes':0,'budget_bytes':1024}

    def close(self):self.closed=True


class GpuBudgetTests(unittest.TestCase):
    def test_native_layout_matches_installed_amd64_sdk(self):
        self.assertEqual(ctypes.sizeof(Luid),8)
        self.assertEqual(ctypes.sizeof(OpenAdapter),12)
        self.assertEqual(ctypes.sizeof(MemoryInfo),56)
        self.assertEqual(MemoryInfo.budget.offset,16)
        self.assertEqual(MemoryInfo.physical_adapter.offset,48)

    def test_explicit_adapter_binding_is_not_guessed_from_model_or_inventory(self):
        self.assertEqual(checked_binding((-1,42),0),((-1,42),0))
        for luid,index in [((0,0),0),((True,1),0),((0,2**32),0),((2**31,1),0),((1,2),True),((1,2),32),('Vulkan0',0)]:
            with self.assertRaises(ValueError):checked_binding(luid,index)

    def test_identity_checked_around_both_queries_and_unknown_never_becomes_zero(self):
        identity={'pid':12,'created':4,'exe':'owned.exe'}
        observer=OwnedGpuBudget(identity,(0,42),api_factory=FakeAPI);api=observer.api
        try:
            value=observer.sample();self.assertEqual(api.calls,[0,1]);self.assertEqual(api.verified,3)
            self.assertEqual(value['local']['current_usage_bytes'],0)
            self.assertFalse(value['nonlocal']['available']);self.assertNotIn('current_usage_bytes',value['nonlocal'])
            identity['pid']=13;self.assertEqual(observer.identity['pid'],12)
            api.changed=True
            with self.assertRaises(RuntimeError):observer.sample()
        finally:observer.close()
        self.assertTrue(api.closed)
        with self.assertRaises(RuntimeError):observer.sample()

    def test_sample_bound_and_constructor_failure_retire_only_owned_handles(self):
        observer=OwnedGpuBudget({'pid':12},(0,42),api_factory=FakeAPI);api=observer.api
        try:
            observer.samples=observer.maximum_samples
            with self.assertRaises(RuntimeError):observer.sample()
            self.assertEqual(api.calls,[])
        finally:observer.close()
        self.assertTrue(api.closed)
        class Changed(FakeAPI):
            def __init__(self,*args):super().__init__(*args);self.changed=True;Changed.instance=self
        with self.assertRaises(RuntimeError):OwnedGpuBudget({'pid':12},(0,42),api_factory=Changed)
        self.assertTrue(Changed.instance.closed)


if __name__=='__main__':unittest.main()
