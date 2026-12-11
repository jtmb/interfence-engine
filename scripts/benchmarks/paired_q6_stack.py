"""Compare aligned and original paired projections with attention and replay."""
from pathlib import Path

from paired_graph_fixture import generate as paired_fixture
from paired_planes import pinned


def generate(source):
    # Use the same serial oracle, interruptible pair and rollback boundaries
    # as the graph experiment, with direct launches on both sides.
    text = paired_fixture(source)
    kernel = pinned(Path(__file__).with_name("paired_q6.inc"),
                    "7b08af76fc82727329bd3f29851af8254d7593ade78de25a59c7f4f99e15f4cb")
    start = text.index("int main(")
    text = text[:start] + kernel + "\n" + text[start:]
    start = text.index("    auto pair_step=")
    end = text.index("        const int width=", start)
    text = text[:start] + r"""    constexpr int blocks=32768*D/256;
    q6_probe::Planes planes{device<int2>(16*blocks),device<int2>(8*blocks),
                            device<int8_t>(16*blocks),device<half>(blocks)};
    CUDA_CHECK(cudaMemGetInfo(&available,&capacity));
    GGML_ASSERT(available>=(1ull<<30));
    auto begin=std::chrono::steady_clock::now();
    q6_probe::split<<<blocks/16,256,0,st>>>((const block_q6_K*)w6,planes);
    CUDA_CHECK(cudaGetLastError());
    CUDA_CHECK(cudaStreamSynchronize(st));
    double setup=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
    std::ofstream("setup.txt")<<available<<" "<<setup<<"\n";
    auto aligned_project=[&](auto k,float * a,float * z,int rows){
        constexpr int cols=decltype(k)::value;
        quantize_row_q8_1_cuda(a,nullptr,scratch,GGML_TYPE_Q6_K,cols,cols,
                                cols*2,cols*2,cols,2,1,1,st);
        q6_probe::project<cols,true><<<rows/2,dim3(32,4),0,st>>>(
            (const block_q6_K*)w6,planes,(const block_q8_1*)scratch,z,rows);
        CUDA_CHECK(cudaGetLastError());
    };
    auto pair_step=[&](int n,bool aligned){
        constexpr bool reuse=true;
        int launches=0;
""" + text[end:]
    start = text.index("                if(op.rows==248320)")
    text = text[:start] + """                if(aligned && op.type==14){
                    for(int low=0;low<op.rows;low+=32768){
                        int rows=std::min(32768,op.rows-low);
                        if(op.cols==D)aligned_project(std::integral_constant<int,D>{},a,z+2*low,rows);
                        else aligned_project(std::integral_constant<int,3*D>{},a,z+2*low,rows);
                        ++launches;
                    }
                } else """ + text[start:].lstrip()
    text = text.replace("    };\n    auto rollback=", """        GGML_ASSERT(launches==(aligned?40:0));
    };
    auto rollback=""")
    start = text.index("    cudaGraphExec_t")
    end = text.index("    for(int order=", start)
    text = text[:start] + text[end:]
    start = text.index("        if(!order && !r && j==1)")
    end = text.index("        const int i=index", start)
    text = text[:start] + text[end:]
    start = text.index("                if(reuse){CUDA_CHECK(cudaGraphLaunch")
    end = text.index('            printf(" %.6f"', start)
    text = text[:start] + """                pair_step(2,reuse);
                CUDA_CHECK(cudaStreamSynchronize(st));
                if(n==1){
                    rollback();
                    CUDA_CHECK(cudaStreamSynchronize(st));
                }
            }
""" + text[end:]
    text = text[:text.index("    CUDA_CHECK(cudaGraphExecDestroy")] + "}\n"
    if "cudaGraph" in text or text.count("launches==(aligned?40:0)") != 1:
        raise ValueError("Unexpected paired fixture structure")
    return text
