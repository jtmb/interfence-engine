"""Isolate selective conversion without loading MMQ, MMVQ or model code."""
from paired_planes import pinned


def generate(source):
    src = pinned(source, "1bd9d896079078fc34f7c17dcb3c1bb2975815b1f8188726b8885326ce8bf754")
    kernels = src[src.index("// One CTA owns"):src.index("int main(")]
    memory = src[src.index("    auto memory="):src.index("    int blocks=0,total=0,num=0;")]
    checks = src[src.index("    auto verify="):src.index("    auto screen=")]
    return r"""
#include <cuda_runtime.h>
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#define GGML_ASSERT(x) do { if(!(x)) { std::fprintf(stderr,"failed line %d\n",__LINE__); std::abort(); } } while(0)
#define CUDA_CHECK(x) GGML_ASSERT((x)==cudaSuccess)
""" + kernels + r"""
int main(){
    cudaDeviceProp prop{};
    CUDA_CHECK(cudaGetDeviceProperties(&prop,0));
    GGML_ASSERT(!std::strcmp(prop.name,"NVIDIA GeForce GTX 1660 Ti"));
    cudaStream_t st;
    CUDA_CHECK(cudaStreamCreateWithFlags(&st,cudaStreamNonBlocking));
    struct Op { int type,cols,rows,tag; };
    const Op ops[]={
#include "ops.inc"
    };
    constexpr int cut=4587520, blocks=cut+4096*48+248320*16;
    constexpr size_t bytes=size_t(blocks)*210;
""" + memory + r"""
    const auto before=memory();
    GGML_ASSERT(before>=bytes+(1ull<<30));
    char * bank=nullptr;
    CUDA_CHECK(cudaMalloc(&bank,bytes));
    std::printf("bank %zu %zu %zu\n",bytes,before,memory());
""" + checks + r"""
    for(int i=0;i<8;i++){
        convert(false);
        convert(true);
    }
    verify(2);
    CUDA_CHECK(cudaFree(bank));
    CUDA_CHECK(cudaStreamDestroy(st));
    std::printf("released %zu\n",memory());
}
"""
