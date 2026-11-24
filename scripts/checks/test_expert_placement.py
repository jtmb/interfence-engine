"""CPU-only load-time expert placement fit; synthetic GGUF, never a model load."""
import copy
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'runtime'))
import expert_placement as placement

MiB = 2**20


def gguf(path, tensors, alignment=32):
    """Minimal GGUFv3: alignment metadata plus (name, nbytes) tensors laid out in order."""
    def s(text): raw = text.encode(); return struct.pack('<Q', len(raw)) + raw
    body = b'GGUF' + struct.pack('<IQQ', 3, len(tensors), 1) + s('general.alignment') + struct.pack('<II', 4, alignment)
    offset = 0; infos = b''
    for name, nbytes in tensors:
        infos += s(name) + struct.pack('<I', 1) + struct.pack('<Q', nbytes) + struct.pack('<IQ', 0, offset)
        offset += (nbytes + alignment - 1) // alignment * alignment
    header = body + infos
    header += b'\0' * ((-len(header)) % alignment)
    Path(path).write_bytes(header + b'\1' * offset)


def plan(layers=2, maximum=6, model='m.gguf'):
    return {'argv': ['-m', model, '--override-tensor', placement.override_for(layers), '--threads', '10'],
            'placement_capabilities': {'adapter': placement.ADAPTER_ID, 'maximum_cpu_layers': maximum,
                                       'static_gpu_bytes_at_saved': 10_000 * MiB}}


PER_LAYER = {i: 300 * MiB for i in range(8)}


class ChooseTests(unittest.TestCase):
    def test_saved_placement_kept_when_it_already_fits(self):
        d = placement.choose(2, PER_LAYER, 10_000*MiB, 12_000*MiB, 1024*MiB, 6)
        self.assertEqual((d['cpu_layers'], d['fits_gpu_reserve']), (2, True))

    def test_extends_by_the_fewest_layers_that_leave_the_reserve(self):
        # Need 10000-moved+1024 <= 10500 -> moved >= 524 MiB -> two layers of 300.
        d = placement.choose(2, PER_LAYER, 10_000*MiB, 10_500*MiB, 1024*MiB, 6)
        self.assertEqual((d['cpu_layers'], d['moved_bytes'], d['fits_gpu_reserve']), (4, 600*MiB, True))

    def test_never_exceeds_maximum_and_reports_unmet_reserve(self):
        d = placement.choose(2, PER_LAYER, 10_000*MiB, 8_000*MiB, 1024*MiB, 6)
        self.assertEqual((d['cpu_layers'], d['fits_gpu_reserve']), (6, False))

    def test_ram_bound_limits_extension(self):
        d = placement.choose(2, PER_LAYER, 10_000*MiB, 9_000*MiB, 1024*MiB, 6,
                             free_ram_bytes=2_700*MiB, ram_reserve_bytes=2_048*MiB)
        self.assertEqual((d['cpu_layers'], d['ram_bound_layers'], d['fits_gpu_reserve']), (4, 4, False))

    def test_refuses_bounds_and_missing_layers(self):
        with self.assertRaises(ValueError): placement.choose(4, PER_LAYER, 1, 1, 0, 3)
        with self.assertRaises(ValueError): placement.choose(2, {0: 1, 1: 1}, 1, 1, 0, 4)


class TransformTests(unittest.TestCase):
    def test_prefix_parsing_accepts_only_contiguous_gate_up_prefixes(self):
        self.assertEqual(placement.prefix_layers(placement.override_for(16)), 16)
        for bad in (r'^blk\.(0|2)\.ffn_(gate|up)_exps\.weight$=CPU',
                    r'^blk\.(1|2)\.ffn_(gate|up)_exps\.weight$=CPU',
                    r'^blk\.(0|1)\.ffn_(gate|up|down)_exps\.weight$=CPU', 'exps=CPU'):
            with self.assertRaises(ValueError): placement.prefix_layers(bad)

    def test_prepare_changes_only_the_override_and_restores_exactly(self):
        original = plan(); before = copy.deepcopy(original)
        decision = placement.choose(2, PER_LAYER, 10_000*MiB, 10_500*MiB, 1024*MiB, 6)
        fitted = placement.prepare(original, decision)
        self.assertEqual(original, before)
        changed = [i for i, (a, b) in enumerate(zip(original['argv'], fitted['argv'])) if a != b]
        self.assertEqual(changed, [3])
        self.assertEqual(placement.prefix_layers(fitted['argv'][3]), 4)
        self.assertEqual(placement.restore(fitted), original)

    def test_restore_refuses_tampering(self):
        decision = placement.choose(2, PER_LAYER, 10_000*MiB, 10_500*MiB, 1024*MiB, 6)
        fitted = placement.prepare(plan(), decision)
        for mutate in (lambda p: p['argv'].__setitem__(3, placement.override_for(5)),
                       lambda p: p['argv'].__setitem__(5, '16'),
                       lambda p: p['placement_policy']['decision'].__setitem__('cpu_layers', 7),
                       lambda p: p['placement_capabilities'].__setitem__('maximum_cpu_layers', 9)):
            tampered = copy.deepcopy(fitted); mutate(tampered)
            with self.assertRaises((ValueError, KeyError)): placement.restore(tampered)

    def test_decision_for_another_recipe_is_refused(self):
        decision = placement.choose(3, PER_LAYER, 10_000*MiB, 10_500*MiB, 1024*MiB, 6)
        with self.assertRaises(ValueError): placement.prepare(plan(2), decision)


class GgufTests(unittest.TestCase):
    def test_extents_follow_alignment_and_feed_a_fit(self):
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root)/'m.gguf')
            tensors = [('token_embd.weight', 100)]
            for i in range(6):
                tensors += [(f'blk.{i}.ffn_gate_exps.weight', 64*(i+1)), (f'blk.{i}.ffn_up_exps.weight', 64),
                            (f'blk.{i}.ffn_down_exps.weight', 64)]
            gguf(path, tensors)
            extents = placement.gguf_tensor_bytes(path)
            self.assertEqual(extents['token_embd.weight'], 128)  # padded to 32-byte alignment
            self.assertEqual(placement.layer_bytes(path), {i: 64*(i+1)+64 for i in range(6)})
            fitted = placement.fit_plan(dict(plan(2, 6, path), placement_capabilities={
                'adapter': placement.ADAPTER_ID, 'maximum_cpu_layers': 6, 'static_gpu_bytes_at_saved': 2000}),
                {'gpu_total': 2600, 'gpu_dedicated': 1000, 'available_ram': 10**9}, 0, 0)
            # Free 1600; need 2000-moved <= 1600 -> layers 2,3 move 256+320=576 bytes.
            self.assertEqual(fitted['placement_policy']['effective_cpu_layers'], 4)
            self.assertEqual(placement.restore(fitted)['argv'][3], placement.override_for(2))

    def test_rejects_non_gguf(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/'x.bin'; path.write_bytes(b'NOPE' + b'\0'*64)
            with self.assertRaises(ValueError): placement.gguf_tensor_bytes(str(path))


if __name__ == '__main__':
    unittest.main()
