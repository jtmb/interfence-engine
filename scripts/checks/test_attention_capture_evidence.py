"""CPU-only capture-oracle tests. No native imports, GPU or model calls."""
import json
from pathlib import Path
import struct
import tempfile
import unittest

from analyze_attention_capture import analyze, analyze_single_op, expected_inputs, fnv
from analyze_q8_attention import reference_values
from verify_attention_single_op import validate_rows


class AttentionCaptureTests(unittest.TestCase):
    def test_single_op_saved_trace_reproduces_every_reference_without_ignoring_paths(self):
        text='\n'.join(f'SINGLE_ATTN_REFERENCE path={name} b={b} h={h} c={c} actual={v} expected={v}'
            for name in ('padded-q8','materialized-q8','materialized-f32')
            for (b,h,c),(v,lo,hi) in reference_values().items())
        self.assertTrue(all(r['failed']==0 for r in analyze_single_op(text).values()))
        bad=text.replace('actual=1.984375','actual=64',1)
        self.assertEqual(analyze_single_op(bad)['padded-q8']['failed'],1)
        with self.assertRaises(ValueError):analyze_single_op('\n'.join(text.splitlines()[:-1]))

    def test_single_op_protocol_keeps_numeric_failures_and_all_three_paths_visible(self):
        rows=[dict(path=name,reference_checks=512,failed=0,max_absolute_error=0.0001,
            absolute_tolerance=0.002,attention_nodes=1,cache_writes_or_gather=False,all_GPU_inputs_unchanged=True)
            for name in ('padded-q8','materialized-q8','materialized-f32')]
        self.assertTrue(validate_rows(rows))
        rows[0].update(failed=500,max_absolute_error=64)
        self.assertFalse(validate_rows(rows))
        for invalid in (rows[:2],[{**r,'absolute_tolerance':0.02} for r in rows],
                [{**r,'max_absolute_error':float('nan')} for r in rows]):
            with self.assertRaises(ValueError):validate_rows(invalid)

    def fixture(self,root):
        expected=expected_inputs()
        for phase in ('before','after'):
            for name,data in expected.items():
                if phase=='before' and name.startswith('padded-'):continue
                self.write(root,phase,name,data,True)
        for name in ('output-padded-q8','output-materialized-q8','output-materialized-f32'):
            self.write(root,'after',name,bytes(2048),False)

    def write(self,root,phase,name,data,reference):
        stem=root/f'step-0-{phase}-{name}'
        stem.with_suffix('.bin').write_bytes(data)
        stem.with_suffix('.json').write_text(json.dumps(dict(step=0,phase=phase,name=name,bytes=len(data),
            actual_hash=fnv(data),expected_hash=fnv(data) if reference else 0,reference_present=reference,
            matches=True,ne=[64,32,1,1],nb=[34,136,4352,4352])))

    def test_oracle_keeps_zero_padding_and_exact_Q8_blocks_separate_from_logical_rows(self):
        values=expected_inputs();packed=values['materialized-k-q8'];padded=values['padded-k-q8']
        self.assertEqual(len(packed),2176);self.assertEqual(len(padded),4284)
        self.assertEqual(padded[:68],packed[:68]);self.assertEqual(padded[68:136],bytes(68))
        self.assertEqual(padded[136:204],packed[68:136]);self.assertEqual(struct.unpack('<e',packed[:2])[0],1/64)
        self.assertEqual(struct.unpack('<e',values['mask'][30:32])[0],float('-inf'))

    def test_complete_exact_readback_does_not_pretend_attention_or_model_passed(self):
        with tempfile.TemporaryDirectory(prefix='attention-capture-evidence-',dir=r'D:\Codex\strata\state\tmp') as temp:
            root=Path(temp);self.fixture(root);result=analyze(root)
            self.assertEqual(result['input_tensors_byte_verified'],22);self.assertEqual(result['readonly_inputs_unchanged'],10)
            self.assertEqual(result['output_tensors_captured'],3);self.assertFalse(result['attention_acceptance'])
            self.assertFalse(result['model_acceptance'])

    def test_self_consistent_corrupt_hash_is_not_a_substitute_for_independent_input_oracle(self):
        with tempfile.TemporaryDirectory(prefix='attention-capture-evidence-',dir=r'D:\Codex\strata\state\tmp') as temp:
            root=Path(temp);self.fixture(root);data=bytearray(expected_inputs()['query']);data[0]^=1
            self.write(root,'before','query',bytes(data),True)
            with self.assertRaises(ValueError):analyze(root)


if __name__=='__main__':unittest.main()
