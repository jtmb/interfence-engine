"""Early output selection on the pinned 33-projection synthetic manifest."""
import q6_prefill
import q6_single


def generate(source, cuda):
    src = q6_prefill.generate(source, cuda)
    single = q6_single.generate(source)
    start = single.index("namespace q6_probe")
    stop = single.index("template <typename Function>", start)
    reader = single[start:stop].replace("run_graph", "run_single")
    src = src.replace("#ifdef BENCH_MMVQ", "#if 1", 1)
    src = src.replace("namespace tiled {", "#define BENCH_MMVQ\n" + reader +
                      "#undef BENCH_MMVQ\nnamespace tiled {", 1)
    src = src.replace("const int count=total/2*width;", """
        GGML_ASSERT(ops[std::size(ops)-4].type==14 && ops[std::size(ops)-4].rows==4096);
        GGML_ASSERT(ops[std::size(ops)-1].type==14 && ops[std::size(ops)-1].rows==248320);
        const int count=(total/2-252416)*width+252416;""")
    src = src.replace("int offset=0,pos=0;", "int offset=0,pos=0,matrix=0;")
    src = src.replace("auto run=[&](auto k){", "const bool selected=++matrix>=32;\n"
                      "                auto run=[&](auto k){")
    start = src.index("                        run_graph<GGML_TYPE_Q6_K,Width")
    end = src.index("                        offset+=", start)
    src = src[:start] + """                        const char * w=bank+offset*210;
                        if(!selected){
                            run_graph<GGML_TYPE_Q6_K,Width::value,cols,Layout::value>(
                                ctx,w,y,scratch,out+pos,rows,st);
                        } else {
                            const float * a=y+(Width::value-1)*cols;
                            if constexpr(Layout::value){
                                quantize_row_q8_1_cuda(a,nullptr,scratch,GGML_TYPE_Q6_K,
                                    cols,cols,cols,cols,cols,1,1,1,st);
                                q6_probe::project<cols><<<rows/2,dim3(32,4),0,st>>>(
                                    w,(const block_q8_1*)scratch,out+pos,rows);
                                CUDA_CHECK(cudaGetLastError());
                            } else {
                                run_single<GGML_TYPE_Q6_K,1,cols>(ctx,w,a,scratch,out+pos,rows,st);
                            }
                        }
""" + src[end:]
    return src.replace("pos+=rows*width;", "pos+=rows*(selected ? 1 : width);")
