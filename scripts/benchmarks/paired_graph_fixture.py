"""Derive a matched CUDA graph probe from the reviewed paired-KV fixture."""
import hashlib
from pathlib import Path


def generate(source, *, direct_pack=False):
    raw = Path(source).read_bytes()
    if hashlib.sha256(raw).hexdigest() != "d1c28ba787afa4019c6c1b47d02c0b76d3568bc8871898a2da19d76d1abae0cd":
        raise ValueError("Expected the 172111 interleaved-KV fixture")
    text = raw.decode().replace("\r\n", "\n")
    start = text.index("        if(n && n<2)for")
    end = text.index("    };", start)
    text = text[:start] + """    };
    auto rollback=[&](){
        for(int h=0;h<L;h++)
            gdn(saved+h*2*X,2,1,initial+h*S,replay_scores+2*h*D,final+h*S,st);
""" + text[end:]
    start = text.index("    for(int order=0;order<2;order++)for(int r=0;r<17;")
    end = text.index("        const int i=index", start)
    text = text[:start] + r"""    cudaGraphExec_t verify_exec{}, rollback_exec{};
    auto capture=[&](auto enqueue,cudaGraphExec_t & exec){
        cudaGraph_t graph{};
        CUDA_CHECK(cudaStreamBeginCapture(st,cudaStreamCaptureModeThreadLocal));
        enqueue();
        CUDA_CHECK(cudaStreamEndCapture(st,&graph));
        size_t nodes=0;
        CUDA_CHECK(cudaGraphGetNodes(graph,nullptr,&nodes));
        GGML_ASSERT(nodes>0);
        CUDA_CHECK(cudaGraphInstantiate(&exec,graph,nullptr,nullptr,0));
        CUDA_CHECK(cudaGraphDestroy(graph));
        return nodes;
    };
    for(int order=0;order<2;order++)for(int r=0;r<25;r++)for(int j=0;j<=4;j++){
        if(j==0 && (order || r))continue;
        const int index=order?5-j:j;
        const bool reuse=index==2 || index==4;
        if(!order && !r && j==1){
            auto begin=std::chrono::steady_clock::now();
            auto nodes=capture([&](){pair_step(2,true);},verify_exec);
            auto undo=capture(rollback,rollback_exec);
            double ms=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
            CUDA_CHECK(cudaMemGetInfo(&available,&capacity));
            GGML_ASSERT(available>=(1ull<<30));
            std::ofstream("setup.txt")<<nodes<<" "<<undo<<" "<<ms<<" "<<available<<"\n";
        }
""" + text[end:]
    text = text.replace("if(w==2)pair_step(n,reuse);else step(n);", """if(w==1)step(0);
            else {
                if(reuse){CUDA_CHECK(cudaGraphLaunch(verify_exec,st));}
                else pair_step(2,true);
                CUDA_CHECK(cudaStreamSynchronize(st));
                if(n==1){
                    if(reuse){CUDA_CHECK(cudaGraphLaunch(rollback_exec,st));}
                    else rollback();
                    CUDA_CHECK(cudaStreamSynchronize(st));
                }
            }""").replace("r==16 && !h", "r==24 && !h")
    if direct_pack:
        text = text.replace("auto pair_step=[&](int n,bool reuse)",
                            "auto pair_step=[&](int n,bool reuse,bool inplace=false)")
        text = text.replace("pair_step(2,true);},verify_exec", "pair_step(2,true,true);},verify_exec")
        start = text.index("                pack<<<", text.index("auto pair_step="))
        end = text.index("width,width,t?", start)
        text = text[:start] + """                float * packed=inplace?saved+h*2*X:tmp;
                pack<<<(X*width+255)/256,256,0,st>>>(z,packed,width,h);
                CUDA_CHECK(cudaGetLastError());
                if(n && !inplace)CUDA_CHECK(cudaMemcpyAsync(saved+h*2*X,tmp,2*X*4,cudaMemcpyDeviceToDevice,st));
                gdn(packed,""" + text[end:]
        text = text.replace("double ms=std::chrono", "GGML_ASSERT(nodes==576 && undo==24);\n            double ms=std::chrono", 1)
    return text.rstrip()[:-1] + """    CUDA_CHECK(cudaGraphExecDestroy(rollback_exec));
    CUDA_CHECK(cudaGraphExecDestroy(verify_exec));
}
"""
