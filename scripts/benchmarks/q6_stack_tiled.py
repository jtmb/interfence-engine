"""Add a resident tiled Q6_K arm to the combined verifier fixture."""
from paired_planes import pinned

COMBINED_PIN = "481209e22f718a1715c33a7a0fd7f390d1aa7af6cd73396ca12caebf0fd856c3"
BANK_PIN = "f73be089a0a26575498553a74e9eeab50f96869a3bf05a97ba62e6f5d5455662"
CONVERT_PIN = "1bd9d896079078fc34f7c17dcb3c1bb2975815b1f8188726b8885326ce8bf754"


def tiled_namespace(bank_source):
    src = pinned(bank_source, BANK_PIN)
    start = src.index("template<int K>\n__global__ void project")
    end = src.index("} // namespace q6_probe", start)
    kernel = src[start:end]
    if "j<2;" not in kernel or "tile+12288" not in kernel:
        raise ValueError("Unexpected width-two kernel")
    return "namespace q6_tiled {\n" + kernel + "} // namespace q6_tiled\n"


def transpose(convert_source):
    src = pinned(convert_source, CONVERT_PIN)
    start = src.index("// One CTA owns")
    end = src.index("// Regenerate a bounded window", start)
    return src[start:end]


def generate(source, bank_source, convert_source):
    text = pinned(source, COMBINED_PIN)
    text = text.replace("#include <windows.h>", "#include <windows.h>\n#include <cstdlib>", 1)
    anchor = "} // namespace q6_probe"
    if text.count(anchor) != 1:
        raise ValueError("Unexpected q6_probe namespace")
    text = text.replace(anchor, anchor + "\n" + transpose(convert_source) +
                        tiled_namespace(bank_source), 1)
    setup = 'std::ofstream("setup.txt")<<available<<" "<<setup<<"\\n";'
    if text.count(setup) != 1:
        raise ValueError("Unexpected setup record")
    text = text.replace(setup, setup + r"""
    const bool tiled_mode=std::getenv("Q6_TILED") && std::atoi(std::getenv("Q6_TILED"))==1;
    char * tiled_bank=nullptr;
    double tiled_setup=0;
    if(tiled_mode){
        auto begin=std::chrono::steady_clock::now();
        CUDA_CHECK(cudaMalloc(&tiled_bank,size_t(blocks)*210));
        CUDA_CHECK(cudaMemcpyAsync(tiled_bank,w6,size_t(blocks)*210,cudaMemcpyDeviceToDevice,st));
        CUDA_CHECK(cudaStreamSynchronize(st));
        transpose_tiles<false><<<blocks/64,256,0,st>>>((unsigned short *)tiled_bank);
        CUDA_CHECK(cudaGetLastError());
        CUDA_CHECK(cudaStreamSynchronize(st));
        tiled_setup=std::chrono::duration<double,std::milli>(std::chrono::steady_clock::now()-begin).count();
    }
    std::ofstream("tiled.txt")<<tiled_setup<<"\n";""", 1)
    call = """        q6_probe::project<cols,true><<<rows/2,dim3(32,4),0,st>>>(
            (const block_q6_K*)w6,planes,(const block_q8_1*)scratch,z,rows);"""
    if text.count(call) != 1:
        raise ValueError("Unexpected aligned projection")
    text = text.replace(call, """        if(tiled_mode)
            q6_tiled::project<cols><<<rows/2,dim3(32,4),0,st>>>(
                tiled_bank,(const block_q8_1*)scratch,z,rows);
        else q6_probe::project<cols,true><<<rows/2,dim3(32,4),0,st>>>(
            (const block_q6_K*)w6,planes,(const block_q8_1*)scratch,z,rows);""", 1)
    return text
