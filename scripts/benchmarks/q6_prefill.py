"""Build original and tiled dense Q6_K MMQ in one private CUDA probe."""
from pathlib import Path

from paired_planes import pinned


def tiled_mmq(cuda, row_metadata):
    # The global MMQ implementation stays the control. Instantiate the same
    # dispatch and math in a private namespace with only weight reads changed.
    cuda = Path(cuda)
    mmq = pinned(cuda / "mmq.cuh", "a8cf42139940831a2bbbb2e76a38442eb2a6c0cc69b93922280d0a3dae66b786")
    loads = pinned(cuda / "mmq-load-tiles.cuh", "c17216917108e4f4e39bd6d747f3b7c0166a8935e8f4d57c8a4ae6b5b3a4c105")
    start = loads.rindex("template <", 0, loads.index("void ggml_cuda_mmq_load_tiles_q6_K("))
    kernel = loads[start:loads.index("\n}", start)+2]
    # Dense, unfused only. MMQ_TILE_NE_K == 32 makes the scale block
    # adjustment (threadIdx.x % 4) / 4 zero.
    lines = kernel.splitlines(True)
    for i, line in enumerate(lines):
        if "const block_q6_K * bxi =" in line:
            lines[i] = """        static_assert(!has_fusion && MMQ_TILE_NE_K==32);
        const int index=kbx0+i*stride;
        const char * tile=x+(index/64)*13440;
        const int local=index%64;
"""
    kernel = "".join(lines)
    for field, offset, size in (("ql", 0, 128), ("qh", 8192, 64), ("scales", 12288, 16)):
        kernel = kernel.replace(f"get_int_b2(bxi->{field},",
                                f"get_int_b4((const uint8_t *)(tile+{offset}+local*{size}),")
    kernel = kernel.replace("bxi->d", "reinterpret_cast<const half *>(tile+13312)[local]")
    if "bxi" in kernel or kernel.count("const int index=") != 3:
        raise ValueError("Unexpected Q6_K load structure")
    if row_metadata:
        # On DP4A a warp owns exactly one row per iteration. Assign one
        # lane to each scale word and a fifth lane to its half factor.
        end = kernel.index("\n    }", kernel.index("const int kq1"))
        kernel = kernel[:end] + """
        static_assert(nrows==1 && warp_size==32);
        if(txi<4)
            x_sc[i*4+i/8+txi]=get_int_b4((const uint8_t *)(tile+12288+local*16),txi);
        if(txi==4)
            x_df[i+i/32]=reinterpret_cast<const half *>(tile+13312)[local];
    }
}"""
    dispatch = mmq[mmq.index("struct ggml_cuda_mmq_util_funcs"):mmq.index("struct mmq_args")]
    launch = mmq[mmq.rindex("template <", 0, mmq.index("static void launch_mul_mat_q(")):]
    launch = launch[:launch.index("\n}")+2]
    # Global CUDA argument types also bring global kernels into ADL.
    body = (dispatch + launch).replace("mul_mat_q", "probe_mul_mat_q")
    return "\nnamespace tiled {\n" + kernel + "\n" + body + "\n}\n"


def generate(source, cuda, *, row_metadata=False, split64=False):
    src = pinned(source, "f73be089a0a26575498553a74e9eeab50f96869a3bf05a97ba62e6f5d5455662")
    start = src.index("namespace q6_probe")
    end = src.index("template<ggml_type type, int width, int k>", start)
    src = src[:start] + tiled_mmq(cuda, row_metadata) + src[end:]
    src = src.replace("int width, int k>", "int width, int k, bool planar>")
    src = src.replace("constexpr int tile = 8;", "constexpr int tile = width==20 ? 24 : 64;")
    src = src.replace("    launch_mul_mat_q<type,", """    if constexpr(planar)
        tiled::launch_probe_mul_mat_q<type, tile, false, GGML_PREC_Q8, false>(ctx, args, stream);
    else launch_mul_mat_q<type,""")
    src = src.replace("2*12288", "64*12288").replace("out=device<float>(total)", "out=device<float>(32*total)")
    start = src.index("    std::vector<float> ref;")
    src = src[:start] + Path(__file__).with_suffix(".inc").read_text()
    if split64:
        if row_metadata:
            raise ValueError("J32 comparison requires direct reads")
        src = src.replace("width==20 ? 24 : 64", "planar ? 32 : 64")
        src = src.replace("    screen(std::integral_constant<int,20>{});", "")
    return src
