"""CPU-only load-time expert placement fit; synthetic GGUF, never a model load."""

import copy
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import expert_placement as placement

MiB = 2**20


def gguf(path, tensors, alignment=32):
    """Minimal GGUFv3: alignment metadata plus (name, nbytes) tensors laid out in order."""

    def s(text):
        raw = text.encode()
        return struct.pack("<Q", len(raw)) + raw

    body = (
        b"GGUF"
        + struct.pack("<IQQ", 3, len(tensors), 1)
        + s("general.alignment")
        + struct.pack("<II", 4, alignment)
    )
    offset = 0
    infos = b""
    for name, nbytes in tensors:
        infos += (
            s(name)
            + struct.pack("<I", 1)
            + struct.pack("<Q", nbytes)
            + struct.pack("<IQ", 0, offset)
        )
        offset += (nbytes + alignment - 1) // alignment * alignment
    header = body + infos
    header += b"\0" * ((-len(header)) % alignment)
    Path(path).write_bytes(header + b"\1" * offset)


def plan(layers=2, maximum=6, model="m.gguf"):
    return {
        "argv": [
            "-m",
            model,
            "--override-tensor",
            placement.override_for(layers),
            "--threads",
            "10",
        ],
        "placement_capabilities": {
            "adapter": placement.ADAPTER_ID,
            "maximum_cpu_layers": maximum,
            "static_gpu_bytes_at_saved": 10_000 * MiB,
        },
    }


PER_LAYER = {i: 300 * MiB for i in range(8)}


def model_file(root, layers=8, unit=64):
    """Synthetic GGUF whose per-layer gate/up expert bytes are exactly 2*unit."""
    path = str(Path(root) / "fit.gguf")
    tensors = []
    for i in range(layers):
        tensors += [
            (f"blk.{i}.ffn_gate_exps.weight", unit),
            (f"blk.{i}.ffn_up_exps.weight", unit),
        ]
    gguf(path, tensors)
    return path


def byte_plan(root, layers=2, maximum=6):
    """The shared plan with a byte-scale declared GPU footprint for the synthetic model."""
    return dict(
        plan(layers, maximum, model_file(root)),
        placement_capabilities={
            "adapter": placement.ADAPTER_ID,
            "maximum_cpu_layers": maximum,
            "static_gpu_bytes_at_saved": 10_000,
        },
    )


# Genuine legacy record: the pinned pre-fix module at HEAD (2ccde37e...) run in
# isolation on the byte_plan fixture produced this fitted plan. The old prepare
# recorded no fits_ram_reserve; the working source must still restore it exactly.
LEGACY_ORIGINAL = {
    "argv": [
        "-m",
        "m.gguf",
        "--override-tensor",
        "^blk\\.(0|1)\\.ffn_(gate|up)_exps\\.weight$=CPU",
        "--threads",
        "10",
    ],
    "placement_capabilities": {
        "adapter": "cpu-expert-prefix-fit-v1",
        "maximum_cpu_layers": 6,
        "static_gpu_bytes_at_saved": 10000,
    },
}

LEGACY_FITTED = {
    "argv": [
        "-m",
        "m.gguf",
        "--override-tensor",
        "^blk\\.(0|1|2|3|4|5)\\.ffn_(gate|up)_exps\\.weight$=CPU",
        "--threads",
        "10",
    ],
    "placement_capabilities": {
        "adapter": "cpu-expert-prefix-fit-v1",
        "maximum_cpu_layers": 6,
        "static_gpu_bytes_at_saved": 10000,
    },
    "placement_policy": {
        "adapter": "cpu-expert-prefix-fit-v1",
        "version": 1,
        "original_argv_sha256": "8a54f23c4fae545a6af6f12c4cafaa8e1b6537b9d1707ca76db74ab3926a4373",
        "original_override": "^blk\\.(0|1)\\.ffn_(gate|up)_exps\\.weight$=CPU",
        "effective_cpu_layers": 6,
        "decision": {
            "saved_cpu_layers": 2,
            "cpu_layers": 6,
            "fits_gpu_reserve": True,
            "reason": "extended to fit the GPU reserve",
            "moved_bytes": 512,
            "projected_gpu_bytes": 9488,
            "projected_free_gpu_bytes": 1112,
            "free_gpu_bytes": 10600,
            "reserve_bytes": 1024,
            "static_gpu_bytes_at_saved": 10000,
            "maximum_layers": 6,
            "ram_bound_layers": 6,
            "free_ram_bytes": 999999744,
            "ram_reserve_bytes": 2048,
            "saved_cpu_expert_bytes": 256,
        },
        "preserves": "Same weights, precision, context, KV, MTP, threads and sampling; only additional pre-existing gate/up expert tensors run on CPU.",
        "tradeoff": "More CPU expert work and mapped RAM per moved layer; avoids GPU oversubscription and driver paging.",
    },
}


class ChooseTests(unittest.TestCase):
    def test_saved_placement_kept_when_it_already_fits(self):
        d = placement.choose(2, PER_LAYER, 10_000 * MiB, 12_000 * MiB, 1024 * MiB, 6)
        self.assertEqual((d["cpu_layers"], d["fits_gpu_reserve"]), (2, True))

    def test_extends_by_the_fewest_layers_that_leave_the_reserve(self):
        # Need 10000-moved+1024 <= 10500 -> moved >= 524 MiB -> two layers of 300.
        d = placement.choose(2, PER_LAYER, 10_000 * MiB, 10_500 * MiB, 1024 * MiB, 6)
        self.assertEqual(
            (d["cpu_layers"], d["moved_bytes"], d["fits_gpu_reserve"]),
            (4, 600 * MiB, True),
        )

    def test_never_exceeds_maximum_and_reports_unmet_reserve(self):
        d = placement.choose(2, PER_LAYER, 10_000 * MiB, 8_000 * MiB, 1024 * MiB, 6)
        self.assertEqual((d["cpu_layers"], d["fits_gpu_reserve"]), (6, False))

    def test_ram_bound_limits_extension(self):
        d = placement.choose(
            2,
            PER_LAYER,
            10_000 * MiB,
            9_000 * MiB,
            1024 * MiB,
            6,
            free_ram_bytes=2_700 * MiB,
            ram_reserve_bytes=2_048 * MiB,
        )
        self.assertEqual(
            (d["cpu_layers"], d["ram_bound_layers"], d["fits_gpu_reserve"]),
            (4, 4, False),
        )

    def test_refuses_bounds_and_missing_layers(self):
        with self.assertRaises(ValueError):
            placement.choose(4, PER_LAYER, 1, 1, 0, 3)
        with self.assertRaises(ValueError):
            placement.choose(2, {0: 1, 1: 1}, 1, 1, 0, 4)


class FitTests(unittest.TestCase):
    """Application refuses an unmet reserve; choose alone stays diagnostic."""

    def test_fit_refuses_when_the_gpu_reserve_cannot_be_met_within_bounds(self):
        with tempfile.TemporaryDirectory() as root:
            original = byte_plan(root)
            before = copy.deepcopy(original)
            # Free 8000; need 10000-moved+1024 <= 8000 -> moved >= 3024, but six
            # layers can move at most four of 128 bytes: no reviewed plan fits.
            with self.assertRaises(ValueError):
                placement.fit_plan(
                    original,
                    {"gpu_total": 9000, "gpu_dedicated": 1000, "available_ram": 10**9},
                    1024,
                    0,
                )
            self.assertEqual(original, before)
            self.assertNotIn("placement_policy", original)
            diagnostic = placement.choose(
                2, {i: 128 for i in range(8)}, 10_000, 8_000, 1024, 6
            )
            self.assertEqual(
                (diagnostic["cpu_layers"], diagnostic["fits_gpu_reserve"]), (6, False)
            )

    def test_fit_meets_the_gpu_reserve_exactly_at_the_maximum_extension(self):
        with tempfile.TemporaryDirectory() as root:
            original = byte_plan(root)
            # Need(6) = 10000-512+1024 = 10512: 10512 free fits exactly, 10511 does not.
            with self.assertRaises(ValueError):
                placement.fit_plan(
                    original,
                    {"gpu_total": 11511, "gpu_dedicated": 1000, "available_ram": 10**9},
                    1024,
                    0,
                )
            fitted = placement.fit_plan(
                original,
                {"gpu_total": 11512, "gpu_dedicated": 1000, "available_ram": 10**9},
                1024,
                0,
            )
            self.assertEqual(fitted["placement_policy"]["effective_cpu_layers"], 6)
            self.assertEqual(placement.restore(fitted), original)

    def test_fit_refuses_when_saved_cpu_experts_consume_the_ram_reserve(self):
        with tempfile.TemporaryDirectory() as root:
            original = byte_plan(root)
            # GPU is ample. The saved 256 CPU-expert bytes plus the 2048 RAM
            # reserve need 2304 available: one byte less refuses even with no
            # additional offload, exactly 2304 keeps the saved placement.
            with self.assertRaises(ValueError):
                placement.fit_plan(
                    original,
                    {"gpu_total": 20_000, "gpu_dedicated": 1000, "available_ram": 2303},
                    0,
                    2048,
                )
            fitted = placement.fit_plan(
                original,
                {"gpu_total": 20_000, "gpu_dedicated": 1000, "available_ram": 2304},
                0,
                2048,
            )
            self.assertEqual(fitted["placement_policy"]["effective_cpu_layers"], 2)
            self.assertEqual(placement.restore(fitted), original)

    def test_choose_still_reports_an_unmet_ram_reserve(self):
        diagnostic = placement.choose(
            2,
            {i: 128 for i in range(8)},
            10_000,
            20_000,
            0,
            6,
            free_ram_bytes=2047,
            ram_reserve_bytes=2048,
        )
        self.assertEqual(
            (
                diagnostic["cpu_layers"],
                diagnostic["fits_gpu_reserve"],
                diagnostic["fits_ram_reserve"],
            ),
            (2, True, False),
        )

    def test_prepare_refuses_a_decision_that_misses_the_reserve(self):
        original = plan()
        before = copy.deepcopy(original)
        unmet = placement.choose(2, PER_LAYER, 10_000 * MiB, 8_000 * MiB, 1024 * MiB, 6)
        self.assertFalse(unmet["fits_gpu_reserve"])
        with self.assertRaises(ValueError):
            placement.prepare(original, unmet)
        with self.assertRaises(ValueError):
            placement.prepare(original, dict(unmet, fits_gpu_reserve=1))
        self.assertEqual(original, before)

    def test_fit_without_capabilities_returns_the_plan_unchanged(self):
        original = {"argv": ["-m", "x.gguf"]}
        sample = {"gpu_total": 1, "gpu_dedicated": 1, "available_ram": 1}
        self.assertIs(placement.fit_plan(original, sample, 0, 0), original)

    def test_legacy_successful_record_without_ram_flag_restores_exactly(self):
        self.assertNotIn(
            "fits_ram_reserve", LEGACY_FITTED["placement_policy"]["decision"]
        )
        self.assertEqual(placement.restore(LEGACY_FITTED), LEGACY_ORIGINAL)


class TransformTests(unittest.TestCase):
    def test_prefix_parsing_accepts_only_contiguous_gate_up_prefixes(self):
        self.assertEqual(placement.prefix_layers(placement.override_for(16)), 16)
        for bad in (
            r"^blk\.(0|2)\.ffn_(gate|up)_exps\.weight$=CPU",
            r"^blk\.(1|2)\.ffn_(gate|up)_exps\.weight$=CPU",
            r"^blk\.(0|1)\.ffn_(gate|up|down)_exps\.weight$=CPU",
            "exps=CPU",
        ):
            with self.assertRaises(ValueError):
                placement.prefix_layers(bad)

    def test_prepare_changes_only_the_override_and_restores_exactly(self):
        original = plan()
        before = copy.deepcopy(original)
        decision = placement.choose(
            2, PER_LAYER, 10_000 * MiB, 10_500 * MiB, 1024 * MiB, 6
        )
        fitted = placement.prepare(original, decision)
        self.assertEqual(original, before)
        changed = [
            i
            for i, (a, b) in enumerate(zip(original["argv"], fitted["argv"]))
            if a != b
        ]
        self.assertEqual(changed, [3])
        self.assertEqual(placement.prefix_layers(fitted["argv"][3]), 4)
        self.assertEqual(placement.restore(fitted), original)

    def test_restore_refuses_tampering(self):
        decision = placement.choose(
            2, PER_LAYER, 10_000 * MiB, 10_500 * MiB, 1024 * MiB, 6
        )
        fitted = placement.prepare(plan(), decision)
        for mutate in (
            lambda p: p["argv"].__setitem__(3, placement.override_for(5)),
            lambda p: p["argv"].__setitem__(5, "16"),
            lambda p: p["placement_policy"]["decision"].__setitem__("cpu_layers", 7),
            lambda p: p["placement_capabilities"].__setitem__("maximum_cpu_layers", 9),
        ):
            tampered = copy.deepcopy(fitted)
            mutate(tampered)
            with self.assertRaises((ValueError, KeyError)):
                placement.restore(tampered)

    def test_decision_for_another_recipe_is_refused(self):
        decision = placement.choose(
            3, PER_LAYER, 10_000 * MiB, 10_500 * MiB, 1024 * MiB, 6
        )
        with self.assertRaises(ValueError):
            placement.prepare(plan(2), decision)


class GgufTests(unittest.TestCase):
    def test_extents_follow_alignment_and_feed_a_fit(self):
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / "m.gguf")
            tensors = [("token_embd.weight", 100)]
            for i in range(6):
                tensors += [
                    (f"blk.{i}.ffn_gate_exps.weight", 64 * (i + 1)),
                    (f"blk.{i}.ffn_up_exps.weight", 64),
                    (f"blk.{i}.ffn_down_exps.weight", 64),
                ]
            gguf(path, tensors)
            extents = placement.gguf_tensor_bytes(path)
            self.assertEqual(
                extents["token_embd.weight"], 128
            )  # padded to 32-byte alignment
            self.assertEqual(
                placement.layer_bytes(path), {i: 64 * (i + 1) + 64 for i in range(6)}
            )
            fitted = placement.fit_plan(
                dict(
                    plan(2, 6, path),
                    placement_capabilities={
                        "adapter": placement.ADAPTER_ID,
                        "maximum_cpu_layers": 6,
                        "static_gpu_bytes_at_saved": 2000,
                    },
                ),
                {"gpu_total": 2600, "gpu_dedicated": 1000, "available_ram": 10**9},
                0,
                0,
            )
            # Free 1600; need 2000-moved <= 1600 -> layers 2,3 move 256+320=576 bytes.
            self.assertEqual(fitted["placement_policy"]["effective_cpu_layers"], 4)
            self.assertEqual(
                placement.restore(fitted)["argv"][3], placement.override_for(2)
            )

    def test_incomplete_gate_up_pair_is_refused_before_fit(self):
        with tempfile.TemporaryDirectory() as root:
            for missing in ("gate", "up"):
                path = str(Path(root) / ("missing-" + missing + ".gguf"))
                tensors = []
                for i in range(8):
                    for kind in ("gate", "up"):
                        if i == 0 and kind == missing:
                            continue
                        tensors.append((f"blk.{i}.ffn_{kind}_exps.weight", 64))
                gguf(path, tensors)
                # Pre-fix a single-sided layer was counted as a complete layer
                # and silently projected; an incomplete pair is not a layer.
                with self.assertRaises(ValueError):
                    placement.layer_bytes(path)
                original = dict(
                    plan(2, 6, path),
                    placement_capabilities={
                        "adapter": placement.ADAPTER_ID,
                        "maximum_cpu_layers": 6,
                        "static_gpu_bytes_at_saved": 10_000,
                    },
                )
                before = copy.deepcopy(original)
                with self.assertRaises(ValueError):
                    placement.fit_plan(
                        original,
                        {
                            "gpu_total": 20_000,
                            "gpu_dedicated": 1000,
                            "available_ram": 10**9,
                        },
                        0,
                        0,
                    )
                self.assertEqual(original, before)

    def test_duplicate_expert_tensor_names_are_refused(self):
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / "duplicate.gguf")
            tensors = []
            for i in range(8):
                tensors += [
                    (f"blk.{i}.ffn_gate_exps.weight", 64),
                    (f"blk.{i}.ffn_up_exps.weight", 64),
                ]
            # A second up tensor for layer 0: presence alone would still look
            # like a complete pair, so duplicate expert names must be refused.
            tensors.append(("blk.0.ffn_up_exps.weight", 64))
            gguf(path, tensors)
            with self.assertRaises(ValueError):
                placement.layer_bytes(path)

    def test_rejects_non_gguf(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "x.bin"
            path.write_bytes(b"NOPE" + b"\0" * 64)
            with self.assertRaises(ValueError):
                placement.gguf_tensor_bytes(str(path))


if __name__ == "__main__":
    unittest.main()
