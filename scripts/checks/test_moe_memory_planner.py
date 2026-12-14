"""MoE memory planner: synthetic GGUF headers only; no network, model load or GPU."""
import io
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import moe_memory_planner as planner

MIB = 2**20


def _string(text):
    raw = text.encode()
    return struct.pack('<Q', len(raw)) + raw


def _kv(key, value):
    out = _string(key)
    if isinstance(value, bool):
        return out + struct.pack('<I?', 7, value)
    if isinstance(value, int):
        return out + struct.pack('<II', 4, value)
    if isinstance(value, str):
        return out + struct.pack('<I', 8) + _string(value)
    if isinstance(value, list):
        if all(isinstance(v, bool) for v in value):
            return out + struct.pack('<IIQ', 9, 7, len(value)) + struct.pack('<' + str(len(value)) + '?', *value)
        return out + struct.pack('<IIQ', 9, 4, len(value)) + struct.pack('<' + str(len(value)) + 'I', *value)
    raise TypeError(value)


def build_gguf(metadata, tensors, alignment=32):
    """Header bytes plus total file size for (name, shape, nbytes) tensors in order."""
    head = b'GGUF' + struct.pack('<IQQ', 3, len(tensors), len(metadata))
    head += b''.join(_kv(k, v) for k, v in metadata.items())
    offset = 0
    for name, shape, nbytes in tensors:
        head += _string(name) + struct.pack('<I', len(shape)) + struct.pack('<' + str(len(shape)) + 'Q', *shape)
        head += struct.pack('<IQ', 8, offset)
        offset += (nbytes + alignment - 1) // alignment * alignment
    start = (len(head) + alignment - 1) // alignment * alignment
    return head, start + offset


# 4 main layers (3 recurrent + 1 attention) plus one NextN layer, 8 experts, top-2
ARCH = 'toymoe'
META = {
    'general.architecture': ARCH,
    ARCH + '.block_count': 5,
    ARCH + '.nextn_predict_layers': 1,
    ARCH + '.expert_count': 8,
    ARCH + '.expert_used_count': 2,
    ARCH + '.embedding_length': 64,
    ARCH + '.attention.head_count': 4,
    ARCH + '.attention.head_count_kv': 2,
    ARCH + '.attention.key_length': 32,
    ARCH + '.attention.value_length': 32,
    ARCH + '.attention.recurrent_layers': [True, True, True, False, False],
    ARCH + '.attention.indexer.key_length': 16,
    ARCH + '.attention.compress_ratios': [0, 0, 0, 4, 4],
    ARCH + '.ssm.conv_kernel': 4,
    ARCH + '.ssm.state_size': 8,
    ARCH + '.ssm.group_count': 2,
    ARCH + '.ssm.inner_size': 32,
    ARCH + '.ssm.time_step_rank': 4,
    ARCH + '.ple.layers': [1],
    ARCH + '.ple.head_vocab_sizes': [100, 100, 100, 100],
}
EXPERT_LAYER = 3 * 32 * MIB  # gate + up + down at 32 MiB each


def toy_tensors():
    tensors = [('token_embd.weight', [64, 1000], 4 * MIB), ('output.weight', [64, 1000], 4 * MIB),
               ('per_layer_token_embd.weight', [16, 400], 400 * 64)]
    for layer in range(5):
        tensors.append(('blk.%d.attn_norm.weight' % layer, [64], 256))
        tensors.append(('blk.%d.ffn_down_shexp.weight' % layer, [64, 64], MIB))
        for kind in ('gate', 'up', 'down'):
            tensors.append(('blk.%d.ffn_%s_exps.weight' % (layer, kind), [64, 32, 8], 32 * MIB))
    return tensors


def toy_inventory():
    head, size = build_gguf(META, toy_tensors())
    return planner.load_inventory([(head, size, {'kind': 'test'})])


class HeaderTests(unittest.TestCase):
    def test_extents_are_exact_aligned_spans(self):
        head, size = build_gguf(META, [('a', [4], 10), ('b', [4], 64)])
        parsed = planner.parse_gguf_header(head, size)
        self.assertEqual([(t['name'], t['bytes']) for t in parsed['tensors']], [('a', 32), ('b', 64)])
        self.assertEqual(parsed['metadata'][ARCH + '.attention.recurrent_layers'], [True, True, True, False, False])

    def test_truncated_prefix_and_duplicates_refuse(self):
        head, size = build_gguf(META, [('a', [4], 32)])
        with self.assertRaisesRegex(planner.PlannerError, 'bounded prefix'):
            planner.parse_gguf_header(head[:-3], size)
        head, size = build_gguf(META, [('a', [4], 32), ('a', [4], 32)])
        with self.assertRaisesRegex(planner.PlannerError, 'duplicate'):
            planner.parse_gguf_header(head, size)
        with self.assertRaisesRegex(planner.PlannerError, 'not a GGUF'):
            planner.parse_gguf_header(b'GGML' + head[4:], size)

    def test_tensor_in_two_shards_refuses(self):
        meta = dict(META, **{'split.count': 2, 'split.no': 0})
        head, size = build_gguf(meta, [('a', [4], 32)])
        other, osize = build_gguf({'general.architecture': ARCH, 'split.count': 2, 'split.no': 1}, [('a', [4], 32)])
        with self.assertRaisesRegex(planner.PlannerError, 'two shards'):
            planner.load_inventory([(head, size, {}), (other, osize, {})])

    def test_missing_or_extra_split_shards_refuse(self):
        meta = dict(META, **{'split.count': 2, 'split.no': 0, 'split.tensors.count': 2})
        first, fsize = build_gguf(meta, [('a', [4], 32)])
        second, ssize = build_gguf({'general.architecture': ARCH, 'split.count': 2, 'split.no': 1}, [('b', [4], 32)])
        with self.assertRaisesRegex(planner.PlannerError, 'all 2 shards'):
            planner.load_inventory([(first, fsize, {})])
        inv = planner.load_inventory([(first, fsize, {}), (second, ssize, {})])
        self.assertEqual(len(inv['tensors']), 2)
        third, tsize = build_gguf({'general.architecture': ARCH, 'split.count': 2, 'split.no': 2}, [('c', [4], 32)])
        with self.assertRaisesRegex(planner.PlannerError, 'all 2 shards'):
            planner.load_inventory([(first, fsize, {}), (second, ssize, {}), (third, tsize, {})])
        unnumbered, usize = build_gguf({'general.architecture': ARCH}, [('b', [4], 32)])
        with self.assertRaisesRegex(planner.PlannerError, 'all 2 shards'):
            planner.load_inventory([(first, fsize, {}), (unnumbered, usize, {})])
        bad = dict(meta, **{'split.tensors.count': 3})
        first, fsize = build_gguf(bad, [('a', [4], 32)])
        with self.assertRaisesRegex(planner.PlannerError, 'declares 3 tensors'):
            planner.load_inventory([(first, fsize, {}), (second, ssize, {})])
        plain, psize = build_gguf(META, [('a', [4], 32)])
        with self.assertRaisesRegex(planner.PlannerError, 'no split.count'):
            planner.load_inventory([(plain, psize, {}), (second, ssize, {})])

    def test_remote_prefix_requires_pinned_revision_and_exact_range(self):
        with self.assertRaisesRegex(planner.PlannerError, '40-character'):
            planner.read_remote_prefix('o/r', 'main', 'f.gguf', 100)

        class Response(io.BytesIO):
            status = 206
            headers = {'Content-Range': 'bytes 0-99/999'}

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with self.assertRaisesRegex(planner.PlannerError, 'not confirmed'):
            planner.read_remote_prefix('o/r', 'a' * 40, 'f.gguf', 100, opener=lambda *a, **k: Response(b'x' * 100))
        data, size, source = planner.read_remote_prefix(
            'o/r', 'a' * 40, 'f.gguf', 999, limit=100, opener=lambda *a, **k: Response(b'x' * 100))
        self.assertEqual((len(data), size, source['kind']), (100, 999, 'remote'))

    def test_remote_header_grows_until_the_header_parses(self):
        head, size = build_gguf(META, toy_tensors())
        body = head + b'\0' * (3 * MIB)
        requested = []

        class Response(io.BytesIO):
            status = 206

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        def opener(request, timeout):
            end = int(request.get_header('Range').split('-')[1])
            requested.append(end + 1)
            response = Response(body[:end + 1])
            response.headers = {'Content-Range': 'bytes 0-%d/%d' % (end, size)}
            return response

        data, _, source = planner.read_remote_header('o/r', 'a' * 40, 'f.gguf', size, limit=3 * MIB, opener=opener)
        self.assertEqual(requested, [2 * MIB])
        self.assertEqual(source['prefix_bytes'], 2 * MIB)
        with self.assertRaisesRegex(planner.PlannerError, 'bounded prefix'):
            planner.read_remote_header('o/r', 'a' * 40, 'f.gguf', size, limit=len(head) - 1,
                                       opener=opener)


class GeometryTests(unittest.TestCase):
    def test_roles_follow_tensor_names_and_metadata_not_model_names(self):
        g = planner.classify(toy_inventory())
        self.assertEqual(g['main_layers'], 4)
        self.assertEqual(g['bytes']['routed_experts'], 4 * EXPERT_LAYER)
        self.assertEqual(g['bytes']['mtp'], EXPERT_LAYER + MIB + 256)
        self.assertEqual(g['bytes']['host_tables'], 4 * MIB)
        self.assertEqual(g['bytes']['file_lookup'], 400 * 64)
        self.assertEqual(g['bytes']['dense_gpu'], 4 * MIB + 4 * (MIB + 256))
        self.assertEqual(g['routed_expert_bytes_per_token'], 4 * EXPERT_LAYER * 2 / 8)
        table = g['lookup_tables'][0]
        self.assertEqual((table['rows_per_token'], table['row_bytes'], table['useful_bytes_per_token']), (4, 64, 256))

    def test_missing_expert_counts_refuse(self):
        meta = dict(META)
        del meta[ARCH + '.expert_used_count']
        head, size = build_gguf(meta, toy_tensors())
        with self.assertRaisesRegex(planner.PlannerError, 'expert_used_count'):
            planner.classify(planner.load_inventory([(head, size, {})]))

    def test_state_matches_hand_computation(self):
        inv = toy_inventory()
        ctx = 1024
        q8 = 34 / 32
        s = planner.state_bytes(inv, ctx, 'q8_0', 'q8_0')
        self.assertEqual(s['attention_layers'], 1)
        self.assertEqual(s['recurrent_layers'], 3)
        self.assertAlmostEqual(s['kv_bytes'], ctx * 2 * (32 + 32) * q8)
        self.assertAlmostEqual(s['indexer_bytes'], ctx * 16 * 2 * q8)
        conv_dim = 32 + 2 * 2 * 8
        self.assertEqual(s['recurrent_bytes'], 3 * 4 * (3 * conv_dim + 4 * 8 * 8))
        with self.assertRaisesRegex(planner.PlannerError, 'cache type'):
            planner.state_bytes(inv, ctx, 'q3_k', 'q8_0')

    def test_mtp_draft_context_uses_draft_types_and_rollback_rows(self):
        inv = toy_inventory()
        ctx, q8 = 1024, 34 / 32
        s = planner.state_bytes(inv, ctx, 'q8_0', 'q8_0')
        m = planner.state_bytes(inv, ctx, 'q8_0', 'q8_0', mtp=True)
        self.assertEqual(m['attention_layers'], 2)
        # NextN layer KV and indexer at the F16 draft default
        self.assertAlmostEqual(m['kv_bytes'], s['kv_bytes'] + ctx * 2 * (32 + 32) * 2)
        self.assertAlmostEqual(m['indexer_bytes'], s['indexer_bytes'] + ctx * 16 * 2 * 2)
        # 1 + draft_n_max recurrent rows per layer
        self.assertEqual(m['recurrent_bytes'], 4 * s['recurrent_bytes'])
        m1 = planner.state_bytes(inv, ctx, 'q8_0', 'q8_0', mtp=True, mtp_type_k='q8_0', mtp_type_v='q8_0', draft_n_max=1)
        self.assertAlmostEqual(m1['kv_bytes'], 2 * s['kv_bytes'])
        self.assertEqual(m1['recurrent_bytes'], 2 * s['recurrent_bytes'])
        self.assertAlmostEqual(s['indexer_bytes'], ctx * 16 * 2 * q8)

    def test_indexer_layout_handles_scalar_ratio_and_override(self):
        meta = dict(META)
        meta[ARCH + '.attention.compress_ratios'] = 4
        head, size = build_gguf(meta, toy_tensors())
        inv = planner.load_inventory([(head, size, {})])
        self.assertAlmostEqual(planner.state_bytes(inv, 1024)['indexer_bytes'], 1024 * 16 * 2 * 34 / 32)
        self.assertAlmostEqual(planner.state_bytes(inv, 1024, indexer_row_values=3)['indexer_bytes'],
                               1024 * 16 * 3 * 34 / 32)

    def test_qwen4_like_geometry_reproduces_known_128k_kv(self):
        # 10 attention layers, 2 KV heads x 256, indexer 128 with k-pool: 1360 + 340 MiB at q8_0
        meta = {'general.architecture': 'x', 'x.block_count': 40, 'x.attention.head_count': 16,
                'x.attention.head_count_kv': 2, 'x.attention.key_length': 256, 'x.attention.value_length': 256,
                'x.attention.recurrent_layers': [i % 4 != 3 for i in range(40)],
                'x.attention.indexer.key_length': 128, 'x.attention.compress_ratios': [4] * 40}
        head, size = build_gguf(meta, [('a', [4], 32)])
        s = planner.state_bytes(planner.load_inventory([(head, size, {})]), 131072)
        self.assertEqual(s['kv_bytes'] / MIB, 1360)
        self.assertEqual(s['indexer_bytes'] / MIB, 340)
        self.assertTrue(any('ssm geometry incomplete' in a for a in s['assumptions']))


class PlacementTests(unittest.TestCase):
    OPTIONS = {'gpu_runtime_mib': 0, 'gpu_compute_mib': 0, 'host_runtime_mib': 0, 'lookup_cache_mib': 0,
               'lookup_pages_mib': 0, 'ram_guard_mib': 0, 'ram_margin_mib': 0,
               'host_bandwidth_gbs': 10.0, 'host_efficiency': 1.0}

    def run_plan(self, vram_mib, ram_mib):
        budget = {'vram_total_bytes': vram_mib * MIB, 'vram_used_bytes': 0, 'ram_available_bytes': ram_mib * MIB}
        return planner.plan(toy_inventory(), budget, context=1024, target_tps=10.0, options=self.OPTIONS)

    def test_cache_mode_duplicates_and_split_mode_is_exclusive(self):
        result = self.run_plan(vram_mib=250, ram_mib=1000)
        cache, split = result['placements'][:2]
        self.assertEqual(cache['ram']['need_bytes'], 4 * MIB + 4 * EXPERT_LAYER)
        self.assertGreater(cache['gpu_expert_cache_bytes'], 0)
        # the last layers go to the GPU first, as --n-cpu-moe keeps the first N on the CPU
        self.assertEqual(split['gpu_expert_layers'], [2, 3])
        self.assertEqual(split['n_cpu_moe'], 2)
        self.assertEqual(split['ram']['need_bytes'], 4 * MIB + 2 * EXPERT_LAYER)
        self.assertTrue(cache['fits'] and split['fits'])
        self.assertEqual(result['verdict'], 'go')
        self.assertFalse(result['model_loaded'] or result['weights_read'])

    def test_shortfall_is_exact_and_verdict_no_go(self):
        result = self.run_plan(vram_mib=250, ram_mib=100)
        cache, split = result['placements'][:2]
        self.assertEqual(cache['additional_ram_needed_bytes'], 4 * MIB + 4 * EXPERT_LAYER - 100 * MIB)
        self.assertEqual(split['additional_ram_needed_bytes'], 4 * MIB + 2 * EXPERT_LAYER - 100 * MIB)
        self.assertEqual(result['verdict'], 'no-go')

    def test_lookup_tables_are_planned_lazy_and_resident(self):
        result = self.run_plan(vram_mib=250, ram_mib=1000)
        modes = [(p['mode'], p['lookup']) for p in result['placements']]
        self.assertEqual(modes, [('cache', 'lazy'), ('split', 'lazy'), ('cache', 'resident'), ('split', 'resident')])
        lazy, resident = result['placements'][1], result['placements'][3]
        self.assertEqual(resident['ram']['need_bytes'] - lazy['ram']['need_bytes'], 400 * 64)
        # a budget between the two requirements fits only the lazy variant: conditional, not go
        between = (lazy['ram']['need_bytes'] + 1000) / MIB
        budget = {'vram_total_bytes': 250 * MIB, 'vram_used_bytes': 0, 'ram_available_bytes': int(between * MIB)}
        r = planner.plan(toy_inventory(), budget, context=1024, options=self.OPTIONS)
        self.assertEqual(r['feasible'], {'lazy': ['split'], 'resident': []})
        self.assertEqual(r['verdict'], 'conditional')

    def test_split_stops_at_first_layer_that_does_not_fit(self):
        # last layer too large for the spare VRAM: llama.cpp --n-cpu-moe cannot skip it
        tensors = [t for t in toy_tensors() if not t[0].startswith('blk.3.ffn_gate_exps')]
        tensors.append(('blk.3.ffn_gate_exps.weight', [64, 32, 8], 400 * MIB))
        head, size = build_gguf(META, tensors)
        inv = planner.load_inventory([(head, size, {})])
        budget = {'vram_total_bytes': 250 * MIB, 'vram_used_bytes': 0, 'ram_available_bytes': 4000 * MIB}
        split = planner.plan(inv, budget, context=1024, options=self.OPTIONS)['placements'][1]
        self.assertEqual(split['gpu_expert_layers'], [])
        self.assertEqual(split['n_cpu_moe'], 4)

    def test_dense_weights_that_do_not_fit_vram_report_vram_shortfall(self):
        result = self.run_plan(vram_mib=5, ram_mib=10000)
        cache = result['placements'][0]
        self.assertFalse(cache['gpu']['fits'])
        self.assertEqual(cache['gpu_expert_cache_bytes'], 0)
        self.assertGreater(cache['additional_vram_needed_bytes'], 0)

    def test_traffic_uses_uniform_routing_and_declared_bandwidth(self):
        split = self.run_plan(vram_mib=250, ram_mib=1000)['placements'][1]
        host_bytes = 4 * EXPERT_LAYER * 2 / 8 / 2
        t = split['traffic_uniform_routing']
        self.assertEqual(t['host_expert_bytes_per_token'], int(host_bytes))
        self.assertAlmostEqual(t['host_expert_gbs_at_target'], round(host_bytes * 10 / 1e9, 3))


class CliTests(unittest.TestCase):
    def test_output_must_stay_in_artifact_root_and_never_overwrites(self):
        head, size = build_gguf(META, toy_tensors())
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as root, \
                tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as other:
            model = Path(root) / 'toy.gguf'
            with model.open('wb') as f:
                f.write(head)
                f.truncate(size)
            old = os.environ.get('INTERFENCE_ARTIFACT_ROOT')
            os.environ['INTERFENCE_ARTIFACT_ROOT'] = root
            try:
                args = ['--shard', str(model), '--context', '1024', '--vram-total-mib', '6144',
                        '--vram-used-mib', '600', '--ram-available-mib', '8000']
                with self.assertRaisesRegex(ValueError, 'artifact root'):
                    planner.main(args + ['--output', str(Path(other) / 'plan.json')])
                out = Path(root) / 'plans' / 'plan.json'
                planner.main(args + ['--output', str(out)])
                self.assertTrue(out.is_file())
                with self.assertRaises(FileExistsError):
                    planner.main(args + ['--output', str(out)])
            finally:
                if old is None:
                    os.environ.pop('INTERFENCE_ARTIFACT_ROOT')
                else:
                    os.environ['INTERFENCE_ARTIFACT_ROOT'] = old


if __name__ == '__main__':
    unittest.main()
