"""Fault metadata parsing and an owned four-MiB Windows child, no model/GPU."""
import ctypes
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import unittest

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from owned_fault_watch import FaultWatch,RegionIndex,WatchEntry,decode_records


class FaultWatchTests(unittest.TestCase):
    def test_bounded_records_preserve_loss_and_unknown_region_metadata(self):
        rows=(WatchEntry*3)();rows[0].pc=0x1234;rows[0].va=0x9876;rows[0].thread_id=123
        rows[1].va=17
        self.assertEqual(decode_records(rows),([(0x1234,0x9876,123)],17))
        with self.assertRaises(ValueError):decode_records(rows[:1])
        self.assertEqual(ctypes.sizeof(WatchEntry),4*ctypes.sizeof(ctypes.c_void_p))
        snapshot={'complete':True,'allocations':[{'allocation_base':4096,'mapped_file':{'name':'owned.dll'},
            'regions':[{'address':4096,'bytes':4096,'type':0x1000000}]}]}
        index=RegionIndex(snapshot)
        self.assertEqual(index.lookup(4096),(4096,'image','owned.dll'))
        self.assertEqual(index.lookup(8192),(None,'not_in_start_snapshot',None))
        with self.assertRaises(ValueError):RegionIndex({**snapshot,'complete':False})
        for seconds in (0,9,True,float('nan')):
            with self.assertRaises(ValueError):FaultWatch({},seconds=seconds)

    @unittest.skipUnless(os.name=='nt','Windows fault metadata API')
    def test_actual_child_fault_addresses_and_unchanged_data_with_exact_retirement(self):
        code=r'''import ctypes,json,sys,hashlib
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.VirtualAlloc.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint32,ctypes.c_uint32];k.VirtualAlloc.restype=ctypes.c_void_p
k.VirtualFree.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_uint32]
size=4*2**20;p=k.VirtualAlloc(None,size,0x3000,4)
if not p:raise ctypes.WinError(ctypes.get_last_error())
try:
 print(json.dumps({'address':p}),flush=True);sys.stdin.readline()
 ctypes.memset(p,0xA5,size)
 before=hashlib.sha256(ctypes.string_at(p,size)).hexdigest();print(json.dumps({'sha256':before}),flush=True)
 sys.stdin.readline();assert hashlib.sha256(ctypes.string_at(p,size)).hexdigest()==before
finally:
 if not k.VirtualFree(p,0,0x8000):raise ctypes.WinError(ctypes.get_last_error())
'''
        child=subprocess.Popen([sys.executable,'-B','-c',code],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        process=psutil.Process(child.pid);identity={'pid':process.pid,'created':process.create_time(),'exe':process.exe(),'argv':process.cmdline()}
        watch=None
        try:
            address=json.loads(child.stdout.readline())['address'];watch=FaultWatch(identity,seconds=1);watch.start()
            child.stdin.write('go\n');child.stdin.flush();self.assertEqual(len(json.loads(child.stdout.readline())['sha256']),64)
            threading.Event().wait(.2);watch.close();result=watch.result()
            self.assertIsNone(result['error']);self.assertGreater(result['records_observed'],0)
            self.assertTrue(any(g['target_allocation_base']==address and g['target_region_type']=='private' for g in result['groups']))
            self.assertTrue(result['worker_retired']);self.assertFalse(result['target_limits_changed'])
            child.stdin.write('exit\n');child.stdin.flush();_,stderr=child.communicate(timeout=5)
            self.assertEqual(child.returncode,0,stderr)
        finally:
            if watch:watch.close()
            if child.poll() is None:
                self.assertEqual(psutil.Process(child.pid).create_time(),identity['created']);child.terminate();child.communicate(timeout=5)
            self.assertTrue(not psutil.pid_exists(child.pid) or psutil.Process(child.pid).create_time()!=identity['created'])


if __name__=='__main__':unittest.main()
