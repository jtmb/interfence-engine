"""Build the single-bank probe from the archived serial-exact fixture."""
from pathlib import Path

from paired_planes import pinned


def generate(source):
    src = pinned(source, "4015a6426dc60846928a6df6e2d3e5076528b06a4d4162cec13c686df1bf7f2b")
    start = src.index("struct Planes {")
    end = src.index("template<int K, bool aligned>", start)
    src = src[:start] + src[end:]
    src = src.replace("template<int K, bool aligned>", "template<int K>")
    src = src.replace("const block_q6_K * weights, Planes p,", "const char * weights,")
    start = src.index("            const auto & w=weights[idx];")
    end = src.index("            const int lo[2]", start)
    src = src[:start] + """            const char * tile=weights+(idx/64)*13440;
            const int local=idx%64;
            const int2 l=reinterpret_cast<const int2 *>(tile)[16*local+q];
            const int2 v=reinterpret_cast<const int2 *>(tile+8192)[8*local+h];
""" + src[end:]
    start = src.index("            const int8_t * sc=")
    end = src.index("#pragma unroll", start)
    src = src[:start] + """            const int8_t * sc=reinterpret_cast<const int8_t *>(tile+12288)+16*local+scale;
            const float d=__half2float(reinterpret_cast<const half *>(tile+13312)[local]);
""" + src[end:]
    return src[:src.index("int main(")] + Path(__file__).with_suffix(".inc").read_text()
