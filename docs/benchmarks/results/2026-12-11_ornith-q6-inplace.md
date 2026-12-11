# Single-bank Q6_K conversion

`mxjlhgva-se-nfuzlb`, private run `2026-12-11_180956_q6-inplace`.
One 1,839,022,080-byte synthetic bank covered all 33 Q6_K matrices
simultaneously. In-place conversion and inverse preserved every byte.
Keep the tiled reader for combined testing; this is not a model load.

## Layout and validation

`q6_inplace.generate` uses the pinned `175731_q6-planes` CUDA source,
dense MMVQ include and operation manifest. Same CUDA 12.4 compute_61
PTX build on GTX 1660 Ti, CUDA cache disabled. Instead of four full
arrays alongside original weights, each CTA reads 64 complete blocks
into 13,440 bytes of shared memory, synchronizes and writes four planes
to the same tile. Byte offsets 0, 8192, 12288 and 13312 hold low bits,
high bits, signed scales and half factors. Each matrix and output chunk
contains whole tiles. No second device bank or global conversion scratch.

Use deterministic window-seeded bytes with bounded positive half factors,
not repeated chunks. Host verification uses two 860,160-byte windows,
regenerating original bytes and walking fields independently of the GPU
word-index permutation. Check the entire converted bank once, the entire
restored bank after the first inverse and again after ten round trips.
Each comparison counted 1,839,022,080 bytes.

Discard `180803` and `180904`: the unbraced assertion macro introduced
a dangling `else`, skipping the forward comparison and checking restored
bytes against the planar layout. Explicit upload synchronization in
`180904` did not resolve it. `180956` uses a braced inverse branch with
`continue` and asserts the compared-byte count. Both failures preserved.

## Measurements

Host dispatch through stream synchronization, 33 launches per conversion.
Excludes allocation, synthetic generation, upload, validation and sampling.
First call includes any first-use module overhead. Warm conversion medians
use the next nine calls.

| Direction | First ms | Warm ms |
| --- | ---: | ---: |
| Original to tiled | 167.7277 | 19.3886 |
| Tiled to original | 22.1485 | 19.0688 |

Free GPU memory: 5128 MiB before allocation, 3374 after, 3372 after
first conversion, 3366 minimum sampled, 5120 after release. The bank
itself is 1753.828125 MiB. The 1024 MiB floor held. These snapshots
exclude other model tensors and KV, and are not peak residency estimates.

Two serial passes (423.3788 ms first use) provided the oracle. Nine
rounds of paired MMVQ, conversion, two tiled pairs, inverse, paired
MMVQ. Exclude first round from warm projection medians and time
conversions separately. All 36 paired results matched serial across
832,512 finite floats and 40 chunks. Both columns differed in every
chunk. All eight forward and eight reverse warm comparisons favored
the tiled reader.

| Position | Original ms | Tiled ms |
| --- | ---: | ---: |
| First round, forward | 10.2954 | 7.4484 |
| First round, reverse | 10.2206 | 7.2892 |
| Warm forward | 7.63600 | 7.21260 |
| Warm reverse | 7.59310 | 7.21035 |
| Warm pooled | 7.61195 | 7.21235 |

The 5.25% reduction saves 0.3996 ms per synthetic Q6_K pair. At that
rate, one forward conversion costs about 420 pairs first use or 49
warm. This assumes the tiled layout stays resident; a production path
would also need compatible prefill and single-token readers or pay to
restore. No live startup, committed throughput or quality inference.
Controller unloaded at both boundaries; watchdog hash unchanged.

SHA-256:

- Results `80c12d3d49044d465e91d9cbbfb017c3ce0f7d695dbeed6ac83976d0b9efdbed`
- CUDA `f73be089a0a26575498553a74e9eeab50f96869a3bf05a97ba62e6f5d5455662`
- Serial `7def958478e4bfecd4bcdef6d882982320bb1f0778477804123cad404fe8a918`
