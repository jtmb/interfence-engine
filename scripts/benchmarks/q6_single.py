"""Specialize the reviewed in-place Q6_K benchmark to single-token reads."""
from paired_planes import pinned


def generate(source):
    src = pinned(source, "f73be089a0a26575498553a74e9eeab50f96869a3bf05a97ba62e6f5d5455662")
    start = src.index("template<int K>\n__global__ void project")
    end = src.index("} // namespace q6_probe", start)
    kernel = src[start:end]
    # Only j indexes the input column. Keep two rows, two dot halves,
    # and exactly the same warp/lane accumulation order.
    if kernel.count("j<2;") != 4:
        raise ValueError("Unexpected column loop count")
    kernel = kernel.replace("j<2;", "j<1;")
    for name in ("acc", "u", "d8", "partial[3]"):
        kernel = kernel.replace(name + "[2][", name + "[1][")
    src = src[:start] + kernel + src[end:]
    src = src.replace("total+=2*op.rows;", "total+=op.rows;").replace("total==832512", "total==416256")
    src = src.replace("std::vector<float> ref;", "std::vector<float> ref[2];")
    src = src.replace("auto measure=[&](int arm)", "auto measure=[&](int arm,int column)")
    start = src.index("                    if(arm==2)")
    end = src.index("                    offset+=rows", start)
    src = src[:start] + """                    const float * a=y+column*cols;
                    if(arm==2){
                        quantize_row_q8_1_cuda(a,nullptr,scratch,GGML_TYPE_Q6_K,cols,cols,
                                              cols,cols,cols,1,1,1,st);
                        q6_probe::project<cols><<<rows/2,dim3(32,4),0,st>>>(
                            w,(const block_q8_1*)scratch,out+pos,rows);
                        CUDA_CHECK(cudaGetLastError());
                    } else {
                        run_graph<GGML_TYPE_Q6_K,1,cols>(ctx,w,a,scratch,out+pos,rows,st);
                    }
""" + src[end:]
    src = src.replace("pos+=2*rows;", "pos+=rows;")
    start = src.index("        if(!arm){ref=")
    end = src.index("    verify(2);", start)
    return src[:start] + r"""        if(!arm){
            ref[column]=result;
            write("serial-"+std::to_string(column)+".f32",result);
        }
        GGML_ASSERT(!memcmp(ref[column].data(),result.data(),total*4));
        std::printf("project %d %d %.6f %zu\n",arm,column,ms,memory());
        std::fflush(stdout);
    };
    measure(0,0);
    measure(0,1);
    for(int round=0;round<17;round++){
        const int first=round%2;
        measure(1,first);
        convert(false);
        measure(2,first);
        measure(2,1-first);
        convert(true);
        measure(1,1-first);
    }
""" + src[end:]
