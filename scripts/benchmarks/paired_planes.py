"""Build the paired Q4_K layout comparison from the pinned synthetic fixture."""
import hashlib
from pathlib import Path


def pinned(path, sha):
    raw = Path(path).read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha:
        raise ValueError(f"Unexpected source: {path}")
    return raw.decode().replace("\r\n", "\n")


PLANES = r"""
struct alignas(16) Meta {
    half2 dm;
    unsigned char scales[12];
};
static_assert(sizeof(Meta)==16 && sizeof(block_q4_K)==144);
__global__ void split(const block_q4_K * src, Meta * meta, int2 * words) {
    const int i=blockIdx.x*blockDim.x+threadIdx.x, b=i/16, lane=i%16;
    if (!lane) {
        meta[b].dm=src[b].dm;
        for(int k=0;k<12;k++) meta[b].scales[k]=src[b].scales[k];
    }
    const int * q=reinterpret_cast<const int *>(src[b].qs)+(lane/4)*8+lane%4;
    words[i]=make_int2(q[0],q[4]);
}
"""


FUSED = r"""
// One warp per 32 input values, four output slices per warp.
__global__ void quantize_slices(const float * x, Slice * dst) {
    __shared__ int packed[32];
    const int lane=threadIdx.x%32;
    const float value=x[blockIdx.x*128+threadIdx.x];
    const float peak=warp_reduce_max<32>(fabsf(value));
    const float d=peak/127.0f;
    const int8_t q=peak==0.0f?0:roundf(value/d);
    reinterpret_cast<int8_t *>(packed)[threadIdx.x]=q;
    __syncwarp();
    if(lane<4) {
        const int group=threadIdx.x/32;
        const int i=blockIdx.x*16+group*4+lane;
        const int lo=packed[group*8+lane], hi=packed[group*8+lane+4];
        const int sum=ggml_cuda_dp4a(0x01010101,hi,ggml_cuda_dp4a(0x01010101,lo,0));
        const int slot=(i/32)*32+(i/4%2)*16+(i/8%4)*4+i%4;
        dst[slot]={lo,hi,sum,__half2float(__float2half_rn(d))};
    }
}
"""


def generate(fixture, *, fused=False, original=False, balanced=False):
    if balanced and not original:
        raise ValueError("Balanced diagnostic requires original weights")
    if original and not fused:
        raise ValueError("Original-layout comparison requires the fused arm")
    src = pinned(fixture, "8472f190213357d57264cd2c19ee22d7454e540a5c8a85d4d57a7748dc85b7f5")
    main = pinned(Path(__file__).with_name("paired_projection.inc"),
                  "70f085c49783fc33fa0f33a1abd0bb640530d6f71786486d3ae99678560559e3")
    lines = src.splitlines(True)
    kernel = "".join(lines[65:152])
    kernel = kernel.replace("template<int K>", PLANES + "\ntemplate<int K, bool planar>")
    kernel = kernel.replace("float * output, int rows)", "float * output, int rows, const Meta * meta, const int2 * words)")
    kernel = kernel.replace("acc[4][8]", "acc[4][2]").replace("partial[4][8]", "partial[4][2]")
    kernel = kernel.replace("j<8;", "j<2;").replace("j=warp*2; j<warp*2+2; ++j", "j=warp; j<2; j+=4")
    start = kernel.index("            const auto & w = weights")
    end = kernel.index("#pragma unroll", start)
    kernel = kernel[:start] + """            const int idx=(row+i)*blocks+b;
            const auto & w=weights[idx];
            dm[i]=__half22float2(planar?meta[idx].dm:w.dm);
            const auto * scales=planar?meta[idx].scales:w.scales;
            const int * v=reinterpret_cast<const int *>(w.qs)+group*8+lane%4;
            const int2 pair=planar?words[idx*16+lane%16]:make_int2(v[0],v[4]);
""" + kernel[end:]
    kernel = kernel.replace("(v[0] >>", "(pair.x >>").replace("(v[4] >>", "(pair.y >>")
    kernel = kernel.replace("w.scales[", "scales[")
    # Keep the reviewed serial and paired MMVQ paths intact.
    body = "".join(lines[155:165]+lines[173:219]+lines[549:572]+lines[586:592])
    start = main.index('    std::printf("admission')
    end = main.index("            // Missing", start)
    main = main[:start] + r"""    constexpr int blocks=12288*D/256;
    auto before=memory();
    auto meta=device<q4_probe::Meta>(blocks);
    auto words=device<int2>(blocks*16);
    auto slices=device<q4_probe::Slice>(2*12288/8);
    auto available=memory();
    auto begin=std::chrono::steady_clock::now();
    q4_probe::split<<<blocks/16,256,0,st>>>((const block_q4_K*)w4,meta,words);
    CUDA_CHECK(cudaGetLastError());
    CUDA_CHECK(cudaStreamSynchronize(st));
    auto setup=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
    std::printf("admission %zu %zu %d %.6f\n",before,available,total,setup);
    std::vector<float> reference;
    for(int order=0;order<2;order++)for(int trial=0;trial<=16;trial++){
        for(int slot=0;slot<4;slot++){
            const int arm=order?3-slot:slot;
            const int width=arm?2:1;
""" + main[end:]
    main = main.replace("                            if (width == 2)", """                            constexpr int cols=decltype(k)::value;
                            if (arm>=2 && decltype(type)::value==GGML_TYPE_Q4_K) {
                                quantize_row_q8_1_cuda(a,nullptr,scratch,GGML_TYPE_Q4_K,cols,cols,
                                    cols*2,cols*2,cols,2,1,1,st);
                                q4_probe::prepare<<<cols/512,128,0,st>>>((const block_q8_1*)scratch,slices);
                                if(arm==3) q4_probe::project<cols,true><<<rows/4,dim3(32,4),0,st>>>(
                                    (const block_q4_K*)w4,slices,z,rows,meta,words);
                                else q4_probe::project<cols,false><<<rows/4,dim3(32,4),0,st>>>(
                                    (const block_q4_K*)w4,slices,z,rows,meta,words);
                                CUDA_CHECK(cudaGetLastError());
                            } else if (width == 2)""")
    main = main.replace("trial == 15", "trial == 16").replace("std::to_string(arm)", "std::to_string(order*4+arm)")
    if fused:
        kernel = kernel.replace(PLANES, PLANES + FUSED)
        start = main.index("                                quantize_row_q8_1_cuda")
        end = main.index("                                CUDA_CHECK(cudaGetLastError()", start)
        main = main[:start] + """                                if(arm==3) {
                                    q4_probe::quantize_slices<<<cols/64,128,0,st>>>(a,slices);
                                } else {
                                    quantize_row_q8_1_cuda(a,nullptr,scratch,GGML_TYPE_Q4_K,cols,cols,
                                        cols*2,cols*2,cols,2,1,1,st);
                                    q4_probe::prepare<<<cols/512,128,0,st>>>((const block_q8_1*)scratch,slices);
                                }
                                q4_probe::project<cols,true><<<rows/4,dim3(32,4),0,st>>>(
                                    (const block_q4_K*)w4,slices,z,rows,meta,words);
""" + main[end:]
    if original:
        # Both custom arms use the same unsplit projector. No weight
        # conversion, duplicate bank, or pre-timing setup kernel.
        start = main.index("    constexpr int blocks=12288*D/256;")
        end = main.index('    std::printf("admission', start)
        main = main[:start] + """    auto before=memory();
    auto slices=device<q4_probe::Slice>(2*12288/8);
    auto available=memory();
    const double setup=0;
""" + main[end:]
        main = main.replace("project<cols,true>", "project<cols,false>")
        main = main.replace("rows,meta,words);", "rows,nullptr,nullptr);")
        if main.count("project<cols,false>") != 1 or "q4_probe::split" in main:
            raise ValueError("Unexpected original-layout dispatch")
    if balanced:
        start = main.index("    for(int order=0;order<2;order++)")
        end = main.index("            const int width=", start)
        main = main[:start] + """    constexpr int schedule[4][4]={{0,1,3,2},{1,2,0,3},{2,3,1,0},{3,0,2,1}};
    for(int trial=0;trial<=8;trial++)for(int order=0;order<4;order++){
        for(int slot=0;slot<4;slot++){
            const int arm=schedule[order][slot];
""" + main[end:]
        main = main.replace("trial == 16", "trial == 8")
    return "".join(lines[:61]) + kernel + body + main
