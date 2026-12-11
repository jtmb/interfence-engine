"""Single-bank synthetic probe: tile only the two early-cropped projections."""
from pathlib import Path

import q6_selected


def generate(source, cuda, *, resident=False):
    src = q6_selected.generate(source, cuda)
    src = src[:src.index("    auto screen=")]
    # This boundary is specific to the pinned fixture, never a runtime rule.
    src = src.replace("    auto verify=", """
    constexpr int tail=4096*48+248320*16;
    const int cut=blocks-tail;
    GGML_ASSERT(cut>0 && cut%4096==0);
    GGML_ASSERT(ops[std::size(ops)-4].type==14 && ops[std::size(ops)-4].cols==12288
                && ops[std::size(ops)-4].rows==4096);
    GGML_ASSERT(ops[std::size(ops)-1].type==14 && ops[std::size(ops)-1].cols==4096
                && ops[std::size(ops)-1].rows==248320);
    auto verify=""")
    src = src.replace("if(mode==2) {", "if(mode==2 || first<cut) {")
    src = src.replace("            auto ptr=reinterpret_cast<unsigned short *>(bank+offset*210);",
                      """            if(offset<cut){
                GGML_ASSERT(offset+n<=cut);
                offset+=n;
                continue;
            }
            auto ptr=reinterpret_cast<unsigned short *>(bank+offset*210);""")
    if src.count("first<cut") != 1 or src.count("offset<cut") != 1:
        raise ValueError("Unexpected verifier or conversion loop")
    screen = Path(__file__).with_suffix(".inc").read_text()
    if resident:
        start = screen.index("            // Fallback cost")
        stop = screen.index("            const auto ready=", start)
        screen = screen[:start] + "            const auto begin=std::chrono::steady_clock::now();\n" + screen[stop:]
        screen = screen.replace("            if(all)convert(false);\n", "")
        screen = screen.replace("if(!all)convert(true);", "convert(true);")
        screen = screen.replace("run_graph<GGML_TYPE_Q6_K,Width::value,cols,false>(",
                                """if(candidate && offset>=cut)
                                    run_graph<GGML_TYPE_Q6_K,Width::value,cols,true>(
                                        ctx,w,y,scratch,out+pos,rows,st);
                                else run_graph<GGML_TYPE_Q6_K,Width::value,cols,false>(""")
    return src + screen
