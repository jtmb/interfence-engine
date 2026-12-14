"""Generate Q6-only and mixed controls using the balanced projection harness."""
from pathlib import Path

from paired_planes import generate as balanced_fixture


def generate(fixture):
    src = balanced_fixture(fixture, fused=True, original=True, balanced=True)
    start = src.index("namespace q4_probe")
    end = src.index("template<ggml_type type, int width, int k>", start)
    src = src[:start] + Path(__file__).with_suffix(".inc").read_text() + "\n" + src[end:]
    start = src.index("    auto slices=device")
    end = src.index("    std::vector<float> reference;", start)
    src = src[:start] + r"""    constexpr int blocks=32768*D/256;
    q6_probe::Planes planes{device<int2>(16*blocks),device<int2>(8*blocks),
                            device<int8_t>(16*blocks),device<half>(blocks)};
    auto available=memory();
    for(int r=0;r<6;r++) {
        auto begin=std::chrono::steady_clock::now();
        q6_probe::split<<<blocks/16,256,0,st>>>((const block_q6_K*)w6,planes);
        CUDA_CHECK(cudaGetLastError());
        CUDA_CHECK(cudaStreamSynchronize(st));
        auto ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
        std::printf("split %zu %zu %.6f\n",before,available,ms);
    }
    for(int scope=0;scope<2;scope++){
    total=0;
    for(auto op:ops) if(scope || op.type==14) total+=2*op.rows;
    std::printf("scope %d %d\n",scope,total);
""" + src[end:]
    src = src.replace("auto a = y + t*op.cols;", "if(!scope && op.type!=14) continue;\n                    auto a = y + t*op.cols;")
    start = src.index("                            if (arm>=2")
    end = src.index("                            } else if (width == 2)", start)
    src = src[:start] + """                            if (arm>=2 && decltype(type)::value==GGML_TYPE_Q6_K) {
                                quantize_row_q8_1_cuda(a,nullptr,scratch,GGML_TYPE_Q6_K,cols,cols,
                                    cols*2,cols*2,cols,2,1,1,st);
                                auto q=(const block_q8_1*)scratch;
                                auto w=(const block_q6_K*)w6;
                                if(arm==3) q6_probe::project<cols,true><<<rows/2,dim3(32,4),0,st>>>(w,planes,q,z,rows);
                                else q6_probe::project<cols,false><<<rows/2,dim3(32,4),0,st>>>(w,planes,q,z,rows);
                                CUDA_CHECK(cudaGetLastError());
""" + src[end:]
    return src.replace("order*4+arm", "scope*16+order*4+arm").rstrip() + "\n}\n"
