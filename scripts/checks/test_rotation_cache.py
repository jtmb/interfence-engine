"""CPU-only exact build hooks, native graph boundary and evidence checks."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_rotation_cache_native as build
from verify_rotation_cache import reference_rows
from verify_sparse_capacity import admission_payload
from audit_rotation_capture import quantize,rotated,hadamard,attention_coordinate
from audit_native_request_boundary import analyze as request_boundary


class RotationCacheTests(unittest.TestCase):
    def test_independent_saved_attention_coordinate_keeps_the_original_numeric_oracle(self):
        self.assertEqual(attention_coordinate(10369),0.16253657639026642)
        self.assertGreater(abs(0.16050532460212708-attention_coordinate(10369)),0.002)
        with self.assertRaises(ValueError):attention_coordinate(65536)

    def test_capture_transform_is_orthogonal_and_requires_complete_groups(self):
        data=[float(i%7-3)/8 for i in range(64)]
        self.assertEqual(hadamard(hadamard(data,64),64),data)
        with self.assertRaises(ValueError):hadamard(data,63)

    def test_first_failed_rotated_row_is_not_an_exact_halfway_rounding_case(self):
        away,ties=quantize(rotated(0,1));even,_=quantize(rotated(0,1),even=True)
        self.assertEqual(ties,[]);self.assertEqual(away,even);self.assertEqual(len(away),544);self.assertEqual(away[128],63)

    def test_independent_Q8_oracle_separately_distinguishes_exact_halfway_rules(self):
        data=[127,0.5,1.5,2.5,-0.5,-1.5,-2.5]+[0]*25
        away,ties=quantize(data);even,_=quantize(data,even=True)
        self.assertEqual(len(ties),6);self.assertNotEqual(away,even)
        self.assertEqual(list(away[2:6]),[127,1,2,3]);self.assertEqual(list(even[2:6]),[127,0,2,2])

    def test_generated_client_only_changes_explicit_fixture_API_and_protocol(self):
        source=(build.REPO/'scripts/checks/native_scheduler_cache_probe.cpp').read_text();result=build.client_source(source)
        self.assertEqual(result.replace('strata_rotation_cache_fixture_v1','strata_scheduler_cache_fixture_v1').replace('rotation-cache-v1','scheduler-cache-v1'),source)
        with self.assertRaises(ValueError):build.client_source('unknown')

    def test_real_graph_builder_is_used_without_precision_or_cache_settings_patch(self):
        text=(build.REPO/'scripts/checks/llama_rotation_cache_fixture.hpp').read_text()
        for token in ('graph.build_attn(','graph.build_attn_mha(','llama_mul_mat_hadamard(','.set_input_k_rot(','.set_input_v_rot(',
            'own.contexts.back()->apply()','cache->get_n_kv(sinfo)','cache->seq_rm(0,logical,-1)','state()==before'):
            self.assertIn(token,text)
        for token in ('ggml_prec_set_acc(','attn_rot=false','llama_model_load_from_file(','ggml_backend_tensor_copy('):self.assertNotIn(token,text)

    def test_actual_padded_span_and_all_reference_rows_are_required(self):
        recipe=dict(target_layers=10,draft_layers=1,head_width=256,query_heads=16)
        text='\n'.join(f'ROTATION_REFERENCE path={path} queries={n} n_kv={span} layers=11 checks={n*11*256*16} max_abs_error=0.001 tolerance=0.002'
            for path,n,span in [('full-builder',16,256),('read-only',4,256),('full-builder',1,65024),('read-only',4,65024),('read-only',4,256)])
        self.assertEqual(sum(r['checks'] for r in reference_rows(text,recipe)),1306624)
        for bad in (text.replace('n_kv=65024','n_kv=32'),text.replace('tolerance=0.002','tolerance=0.02'),text+'\nROTATION_PACKED_FAILED',text.rsplit('\n',1)[0]):
            with self.assertRaises(ValueError):reference_rows(bad,recipe)

    def test_rotation_admission_includes_complete_virtual_capacity_and_workspace(self):
        d=dict(capacity_bytes=1568669696,workspace_admission_bytes=256*2**20)
        self.assertEqual(admission_payload('rotation-cache',d,d),1837105152)
        with self.assertRaises(ValueError):admission_payload('rotation-cache',{}, {})

    def test_request_source_gate_refuses_missing_status_cleanup_or_destructive_error_evidence(self):
        core=b'const auto * res = process_ubatch(ubatch, ctx_type_to_graph_type(cparams.ctx_type), mctx.get(), status); memory->seq_rm(s, pos_min[s], -1); case GGML_STATUS_ABORTED:      return  2; case GGML_STATUS_ALLOC_FAILED: return -2;'
        server=b'if (ret < -1) { err = "Compute error."; TODO: handle ret == 2 (abort) send_error(slot, err); slot.release(); slot.prompt_clear(); throw std::runtime_error(err);'
        result=request_boundary(core,server);self.assertFalse(result['pressure_can_be_promoted_as_safe_backpressure'])
        with self.assertRaises(ValueError):request_boundary(core,server.replace(b'slot.prompt_clear();',b''))
