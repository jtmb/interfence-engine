"""Move the restored-bank readback across the first warm conversion pair."""
from paired_planes import pinned


def generate(source):
    src = pinned(source, "813971db787f87fdbe0c600b1788510265f0f51972d92d4d0a00da9b9205b80c")
    src = src.replace("int main(){", """#include <thread>
int main(int argc,char ** argv){
    GGML_ASSERT(argc==3 && std::strlen(argv[1])==1);
    const char arm=argv[1][0];
    const double delay=std::atof(argv[2]);
    GGML_ASSERT(arm=='R' || arm=='I' || arm=='H');
    GGML_ASSERT(arm=='H' ? (delay>0 && delay<30000) : delay==0);
""")
    start = src.index("    verify(2);", src.index("    verify(1);"))
    stop = src.index("    verify(2);", start+1)
    return src[:start] + r"""
    // R: readback before pair 1. I/H: move it to just before pair 2.
    for(int i=0;i<8;i++){
        const auto start=std::chrono::steady_clock::now();
        if(i==(arm=='R' ? 0 : 1)) verify(2);
        if(i==0 && arm=='H')
            std::this_thread::sleep_for(std::chrono::duration<double,std::milli>(delay));
        const auto end=std::chrono::steady_clock::now();
        convert(false);
        convert(true);
        std::printf("gap %d %.6f %zu\n",i+1,
            std::chrono::duration<double,std::milli>(end-start).count(),memory());
    }
""" + src[stop:]
