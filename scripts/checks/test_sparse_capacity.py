"""CPU-only backing protocol admission; no model, Vulkan or controller requests."""
import unittest

from verify_sparse_capacity import CAPACITY, UNIT, operations, validate


class SparseCapacityTests(unittest.TestCase):
    def q8_frame(self):
        return {**self.frame(393216),'fixture':'q8-lifecycle-v1','cache_type':'Q8_0',
            'padded_attention_stride_rows':2,'attention_tolerance':0.002,'attention_max_abs_error':0.0001,
            'GGML_compute_checks':512,'Q8_reference_checks':2304,'zero_checks':100,'preserve_checks':100,
            'negative_checks':5,'clear_checks':0,'restore_checks':0,'saved_state_bytes':0,'packed_state_hash':42}

    def test_q8_evidence_requires_unchanged_precision_numeric_error_and_complete_references(self):
        frame=self.q8_frame();validate(frame,'verify','sparse',{},'ggml-q8')
        for key,value in (('cache_type','F32'),('attention_tolerance',0.02),('attention_max_abs_error',float('nan')),
                ('attention_max_abs_error',0.0021),('GGML_compute_checks',511),('Q8_reference_checks',0),
                ('padded_attention_stride_rows',1),('packed_state_hash',None)):
            with self.assertRaises(ValueError):validate({**frame,key:value},'verify','sparse',{},'ggml-q8')

    def test_q8_lifecycle_requires_saved_cleared_and_restored_state_without_backing_change(self):
        frame=self.q8_frame()
        with self.assertRaises(ValueError):validate(frame,'save','sparse',frame,'ggml-q8')
        frame.update(saved_state_bytes=2584,clear_checks=393216,restore_checks=2584)
        for operation in ('save','clear','restore'):validate(frame,operation,'sparse',frame,'ggml-q8')
        with self.assertRaises(ValueError):validate({**frame,'restore_checks':2583},'restore','sparse',frame,'ggml-q8')
        with self.assertRaises(ValueError):validate({**frame,'backed_bytes':458752},'clear','sparse',frame,'ggml-q8')
        self.assertEqual(operations('sparse','ggml-q8').count('recheck'),1)
        self.assertIn('restore',operations('dense','ggml-q8'))

    def test_native_GGML_protocol_requires_compute_zero_and_refusal_evidence(self):
        frame={**self.frame(65536),'GGML_compute_checks':48,'zero_checks':100,'negative_checks':2}
        validate(frame,'verify','sparse',{},'ggml-kv')
        for key in ('GGML_compute_checks','zero_checks','negative_checks','verified_bytes'):
            with self.assertRaises(ValueError):validate({**frame,key:0},'verify','sparse',{},'ggml-kv')
        self.assertEqual(operations('sparse','ggml-kv').count('verify'),2)
        with self.assertRaises(ValueError):operations('sparse','unknown')

    def frame(self,backed):
        return dict(mode='sparse',capacity_bytes=CAPACITY,model_loaded=False,backed_bytes=backed,
            memory_flags=7,device_address=123,initialized_bytes=backed,verified_bytes=backed,full_data_hash=456)

    def test_expansion_reaches_full_original_capacity_and_verifies_each_prefix(self):
        ops=operations('sparse')
        self.assertEqual(ops.count('grow'),3);self.assertEqual(ops.count('verify'),4)
        self.assertEqual(operations('dense').count('grow'),0)
        for backed in (UNIT*2,UNIT*3,CAPACITY):
            validate(self.frame(backed),'grow','sparse',self.frame(backed-UNIT))
        with self.assertRaises(ValueError):operations('unknown')

    def test_initial_saving_cannot_reduce_logical_capacity_or_change_memory_placement(self):
        frame=self.frame(UNIT);validate(frame,'allocate','sparse',{})
        for key,value in (('capacity_bytes',UNIT),('memory_flags',6),('backed_bytes',CAPACITY),('model_loaded',True)):
            with self.assertRaises(ValueError):validate({**frame,key:value},'allocate','sparse',{})

    def test_growth_must_preserve_address_and_full_data_verification(self):
        frame=self.frame(UNIT*2);previous=self.frame(UNIT)
        with self.assertRaises(ValueError):validate({**frame,'device_address':124},'grow','sparse',previous)
        with self.assertRaises(ValueError):validate({**frame,'verified_bytes':UNIT},'verify','sparse',previous)
        with self.assertRaises(ValueError):validate({**frame,'full_data_hash':None},'verify','sparse',previous)
        with self.assertRaises(ValueError):validate(frame,'release','sparse',previous)


if __name__=='__main__':unittest.main()
