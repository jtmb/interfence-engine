"""Pure page selection plus owned Windows read-only mapped-data verification."""
import ctypes
import hashlib
import mmap
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from owned_phase_probe import PhaseProbe,WorkingSetEntry,cpu_ranges,sample_addresses
from analyze_phase_probe import analyze


class PhaseProbeTests(unittest.TestCase):
    def test_gpu_budget_sampling_is_read_only_separate_bounded_and_one_second(self):
        probe=PhaseProbe.__new__(PhaseProbe);probe.samples=[];probe.gpu_samples=[];probe.last_gpu_sample=None;probe.error=None
        class Done:
            def __init__(self):self.count=0
            def is_set(self):return self.count>=5
            def wait(self,seconds):self.count+=1
        class Budget:
            def __init__(self):self.calls=0
            def sample(self):
                self.calls+=1
                return {'local':{'available':True,'current_usage_bytes':1024},'nonlocal':{'available':True}}
        probe.done=Done();probe.gpu_budget=Budget();probe.memory=lambda:{'owned_cpu_metadata':True}
        with patch('owned_phase_probe.time.monotonic',side_effect=[10,10.25,10.5,10.75,11]):probe.collect()
        self.assertIsNone(probe.error);self.assertEqual(len(probe.samples),5);self.assertEqual(len(probe.gpu_samples),2)
        self.assertEqual(probe.gpu_budget.calls,2)

    def test_failed_gpu_query_stays_a_diagnostic_error_not_a_zero_sample(self):
        probe=PhaseProbe.__new__(PhaseProbe);probe.samples=[];probe.gpu_samples=[];probe.last_gpu_sample=None;probe.error=None
        class Done:
            def is_set(self):return False
        class Budget:
            def sample(self):return {'local':{'available':False},'nonlocal':{'available':True}}
        probe.done=Done();probe.gpu_budget=Budget();probe.memory=lambda:{'owned_cpu_metadata':True}
        probe.collect()
        self.assertIn('GPU-budget query failed',probe.error);self.assertEqual(probe.gpu_samples,[])

    def test_analysis_distinguishes_owned_counter_deltas_from_sampling_and_gpu_claims(self):
        frames=[]
        for index,phase in enumerate(('before_request','first_token','after_request')):
            frames.append({'phase':phase,'at':1+index*10,'cpu':{'user':index*20,'system':index},
                'process_memory':{'num_page_faults':index*100,'wset':index*4096},'io':{'read_bytes':index*8192},
                'sampled_pages':10,'valid_sampled_pages':index*4})
        observation={'error':None,'worker_retired':True,'frames':frames,'selection':{'sampled_pages':10},
            'target_memory_mutations':False}
        result=analyze(observation)
        self.assertEqual(result['phases'][0]['mean_cpu_core_equivalents'],2.1)
        self.assertEqual(result['sampled_cpu_tensor_residency_fractions'],[0,.4,.8])
        self.assertFalse(result['target_memory_mutated'])
        with self.assertRaises(ValueError):analyze({**observation,'worker_retired':False})
        with self.assertRaises(ValueError):analyze({**observation,'frames':frames[:2]})

    def test_only_explicit_cpu_tensor_ranges_are_selected_from_complete_header(self):
        header={'header_end':123,'artifact_bytes':4096,'metadata':{},'tensors':[
            {'name':'cpu.tensor','offset':0},{'name':'gpu.tensor','offset':2048}]}
        self.assertEqual(cpu_ranges(header,['--override-tensor','^cpu\\.tensor$=CPU']),
            [{'name':'cpu.tensor','offset':128,'bytes':2048}])
        for args in ([],['--override-tensor','cpu.tensor=GPU'],['--override-tensor','missing=CPU']):
            with self.assertRaises(ValueError):cpu_ranges(header,args)

    def test_sampling_is_bounded_deduplicated_and_contains_only_complete_selected_pages(self):
        ranges=[{'offset':3,'bytes':10*2**20},{'offset':20*2**20,'bytes':9*2**20}]
        addresses=sample_addresses(0,ranges,maximum_pages=64)
        self.assertLessEqual(len(addresses),64);self.assertEqual(len(set(addresses)),len(addresses))
        for address in addresses:
            self.assertEqual(address%4096,0)
            self.assertTrue(any(row['offset']<=address and address+4096<=row['offset']+row['bytes'] for row in ranges))
        for limit in (0,True,4097):
            with self.assertRaises(ValueError):sample_addresses(0,ranges,maximum_pages=limit)
        self.assertEqual(ctypes.sizeof(WorkingSetEntry),2*ctypes.sizeof(ctypes.c_void_p))

    @unittest.skipUnless(os.name=='nt','Windows sampled residency API')
    def test_actual_owned_mapping_remains_identical_and_probe_thread_retires(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as directory:
            path=Path(directory)/'owned-residency-fixture.bin';path.write_bytes(b'\xA5'*(16*2**20))
            original=hashlib.sha256(path.read_bytes()).hexdigest();process=psutil.Process()
            identity={'pid':process.pid,'created':process.create_time(),'exe':process.exe(),'argv':process.cmdline()}
            probe=None
            with path.open('rb') as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as mapped:
                self.assertEqual(hashlib.sha256(mapped).hexdigest(),original)
                try:
                    probe=PhaseProbe(identity,str(path),path.stat().st_size,[{'name':'synthetic.cpu','offset':4096,'bytes':8*2**20}])
                    probe.observe('test');self.assertIsNone(probe.error)
                    self.assertEqual(probe.frames[0]['valid_sampled_pages'],probe.frames[0]['sampled_pages'])
                    self.assertEqual(hashlib.sha256(mapped).hexdigest(),original)
                finally:
                    if probe:probe.close()
                self.assertTrue(probe.result()['worker_retired'])
                self.assertFalse(probe.result()['target_memory_mutations'])
            self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(),original)


if __name__=='__main__':unittest.main()
