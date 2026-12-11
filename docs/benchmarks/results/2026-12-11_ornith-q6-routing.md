# Next Q6_K prefill screen after the J64 miss

`mxjm3mj6-tw-8be73k`. Ten research questions checked against the vendored
llama.cpp source. These are fixture design constraints, not installed
binary measurements. CUDA references below use `ggml/src/ggml-cuda`.

1. **Output count.** `src/models/qwen35.cpp:178-196,215-233` can gather
   selected rows before the final FFN or later before the head. With
   early selection, test only the final input column for the last FFN
   down projection and head. Keep all-logit requests as separate gates.
2. **Dispatch.** For eligible dense Q6_K on the forced DP4A route,
   `ggml-cuda.cu:2065-2073`, `mmvq.cu:427`, `mmvq.cuh:3` and
   `mmq.cu:398-447` imply MMVQ through eight columns, then MMQ. Thus
   selected rows need a real width-one control, not a slice of MMQ output.
3. **Tile choice.** `mmq-config-pascal-dp4a.cuh:142-146` permits J32
   instead of J64 with I64, 256 threads, no stream-K. Two column tiles
   can reuse X through L2 (`mmq.cuh:1468-1472`) but repeat X unpacking.
4. **Order.** `mmq-vec-dot.cuh:989-1004` keeps ascending K contributions
   per result; `vecdotq.cuh:666-678` handles integer dot products. Still
   require bytes against J64 before accepting any change of tile width.
5. **Shared memory.** `mmq.cuh:391,422-428,1440-1444` gives X =
   (4160 + 66 + 264) * 4 = 17960 bytes. With padded Y and IDs, J64
   costs 27432 bytes, J32 costs 23208. Both fit at most two CTAs per
   64 KiB by shared memory alone; no assumed occupancy gain.
6. **Padding.** `mmq.cu:254-261` rounds a full activation tile to
   1024-byte chunks: reserve 4096/5120/9216 bytes for J24/32/64.
   `mmq.cuh:471-476` suppresses invalid output stores. The fixture's
   3145728-byte scratch exceeds even 64 * 12288 * 36 / 32 + 9216.
7. **Scale traffic.** Reject the suggestion to read only two scale
   words. `mmq.cuh:963,979` invokes both K offsets 0 and 32. The
   `k0/16` in `mmq-vec-dot.cuh:1000` reaches words 2 and 3 too.
8. **Addressing.** At K4096/12288 row strides are 16/48 blocks,
   both period four modulo 64. Any hoist must carry across tile
   boundaries and preserve the absolute block index including K offset.
9. **Upload.** `ggml-cuda.cu:828-834,2652-2659` has separate sync and
   async copies. `ggml-backend.cpp:405-409` allows partial writes.
   Only convert complete owned tiles after all bytes arrive, ordered
   with the upload stream; never mark partial data ready.
10. **Other readers.** `getrows.cu:363-365` and `convert.cu:317-319`
    expect ordinary blocks. Exclude shared embedding weights and any
    tensor with unhandled readers, including cuBLAS fallback. No global
    reinterpretation of Q6_K is safe.

Next isolate J32 on the failing all-logit width 64 with fresh original
J64 controls and archived bytes. Keep J24 for width 20. Independently
measure early-selected final FFN/head with the reviewed single-column
reader. Neither test cancels the other, and neither qualifies deployment.
