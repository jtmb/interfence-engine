"""Time the first selected prompt and decode before any verification readback."""
from paired_planes import pinned


def generate(source):
    src = pinned(source, "1bd9d896079078fc34f7c17dcb3c1bb2975815b1f8188726b8885326ce8bf754")
    start = src.index("// One CTA owns")
    end = src.index("// Regenerate a bounded window", start)
    signature = "void transpose_native(unsigned short * ptr,int n,bool restore,cudaStream_t st)"
    native = '#include <cuda_runtime.h>\n' + src[start:end] + signature + """{
    if(restore) transpose_tiles<true><<<n/64,256,0,st>>>(ptr);
    else transpose_tiles<false><<<n/64,256,0,st>>>(ptr);
}
"""
    src = src[:start] + signature + ";\n" + src[end:]
    start = src.index("            if(restore) transpose_tiles")
    end = src.index("            CUDA_CHECK(cudaGetLastError());", start)
    src = src[:start] + "            transpose_native(ptr,n,restore,st);\n" + src[end:]
    src = src.replace("    verify(0);", """    constexpr int prompt=163840*20+252416, decode=416256;
    GGML_ASSERT(!std::strcmp(argv[1],"O") || !std::strcmp(argv[1],"T"));
    const bool candidate=argv[1][0]=='T';
    CUDA_CHECK(cudaMemsetAsync(out,255,(prompt+decode)*4,st));
    CUDA_CHECK(cudaMemsetAsync(scratch,0,64*12288*sizeof(int),st));
    verify(0);""")
    src = src.replace("        auto begin=std::chrono::steady_clock::now();", "")
    start = src.index("        double ms=", src.index("    auto convert="))
    body = src[src.index("            int offset=0,pos=0;", start):
               src.index("            const auto end=", start)]
    return native, src[:start] + r"""        GGML_ASSERT(offset==blocks);
    };
    auto project=[&](auto width_tag,float * out,int count){
        using Width=decltype(width_tag);
        constexpr bool all=false;
""" + body + r"""        GGML_ASSERT(offset==blocks && pos==count);
    };
    using Clock=std::chrono::steady_clock;
    const auto start=Clock::now();
    if(candidate)convert(false);
    const auto converted=Clock::now();
    project(std::integral_constant<int,20>{},out,prompt);
    const auto prefetched=Clock::now();
    project(std::integral_constant<int,1>{},out+prompt,decode);
    const auto end=Clock::now();
    std::printf("cumulative %.6f %.6f %.6f %zu\n",
        std::chrono::duration<double,std::milli>(converted-start).count(),
        std::chrono::duration<double,std::milli>(prefetched-start).count(),
        std::chrono::duration<double,std::milli>(end-start).count(),memory());
    write("prompt.f32",readback(out,prompt));
    write("decode.f32",readback(out+prompt,decode));
    verify(candidate ? 1 : 2);
    if(candidate)convert(true);
    verify(2);
    CUDA_CHECK(cudaFree(bank));
    std::printf("released %zu\n",memory());
}
"""
