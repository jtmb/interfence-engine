"""Snapshot ABI/identity checks and an own-process metadata-only Windows probe."""
import ctypes
import hashlib
import os
from pathlib import Path
import sys
import subprocess
import unittest

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from owned_thread_pc_probe import ThreadEntry,ThreadPcProbe,decode_entry


class ThreadPcTests(unittest.TestCase):
    def test_context_control_abi_identity_and_flags_are_required(self):
        self.assertEqual(ctypes.sizeof(ThreadEntry),120)
        self.assertEqual(ThreadEntry.created.offset,52)
        buffer=(ctypes.c_ubyte*1232)();base=ctypes.addressof(buffer)
        ctypes.c_uint32.from_address(base+48).value=0x100001
        ctypes.c_uint64.from_address(base+248).value=0x12345678
        entry=ThreadEntry();entry.process_id=10;entry.thread_id=20;entry.context=base;entry.context_bytes=1232
        value=decode_entry(entry,10);self.assertEqual(value['pc'],0x12345678)
        with self.assertRaises(ValueError):decode_entry(entry,11)
        entry.context_bytes=128
        with self.assertRaises(ValueError):decode_entry(entry,10)
        entry.context_bytes=1232;ctypes.c_uint32.from_address(base+48).value=0
        with self.assertRaises(ValueError):decode_entry(entry,10)
        entry.flags=1;self.assertIsNone(decode_entry(entry,10))

    @unittest.skipUnless(os.name=='nt','Windows snapshot APIs')
    def test_actual_self_snapshot_preserves_data_and_releases_handles(self):
        process=psutil.Process();identity={'pid':process.pid,'created':process.create_time(),'exe':process.exe(),'argv':process.cmdline()}
        data=bytearray(b'\xA5'*(4*2**20));before=hashlib.sha256(data).hexdigest();probe=None
        try:
            probe=ThreadPcProbe(identity);frame=probe.capture()
            self.assertGreater(len(frame['threads']),0)
            self.assertTrue(all(row['pc']>0 and row['thread_id']>0 for row in frame['threads']))
            self.assertEqual(hashlib.sha256(data).hexdigest(),before)
            probe.reader.identity['created']-=1
            with self.assertRaises(RuntimeError):probe.capture()
        finally:
            if probe:probe.close()
        self.assertIsNone(probe.handle);self.assertIsNone(probe.result()['error'])

    @unittest.skipUnless(os.name=='nt','Windows remote snapshot ownership')
    def test_remote_child_snapshot_descriptor_is_freed_in_capturing_process(self):
        from qwen36_allocation_guard import DiagnosticOwnership
        owner=DiagnosticOwnership();child=None;probe=None
        try:
            child=subprocess.Popen([sys.executable,'-B','-u','-c',
                'import sys; data=bytearray(b"x"*4194304); print("ready",flush=True); sys.stdin.read(1); assert data==b"x"*4194304'],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,creationflags=0x4|0x08000000)
            owner.attach(child);process=psutil.Process(child.pid)
            identity={'pid':process.pid,'created':process.create_time(),'exe':process.exe(),'argv':process.cmdline()}
            process.resume();self.assertEqual(child.stdout.readline().strip(),b'ready')
            probe=ThreadPcProbe(identity)
            for _ in range(3):self.assertGreater(len(probe.capture()['threads']),0)
            self.assertIsNone(probe.error)
            probe.close();probe=None
            child.stdin.write(b'x');child.stdin.flush();self.assertEqual(child.wait(timeout=10),0)
        finally:
            if probe:probe.close()
            if child:owner.retire(child)
            self.assertEqual(owner.active(),0);owner.close()


if __name__=='__main__':unittest.main()
