"""Pure source transform for Q8 F32 reciprocal residual refinement only."""
from build_native_workspace import replace_once


def patch_shader(text):
    start=text.index('#if defined(DATA_A_Q8_0)');end=text.index('#if defined(DATA_A_Q1_0)',start)
    old=text[start:end]
    replacement='''    const float id_approx = (d != 0.0) ? 1.0/d : 0.0;
    // Correct the reciprocal residual in F32 before quantization.
    const bool refine = d > 0.0 && !isinf(d) && !isinf(id_approx);
    precise float residual = refine ? fma(-d, id_approx, 1.0) : 0.0;
    precise float id = refine ? fma(id_approx, residual, id_approx) : id_approx;'''
    return replace_once(text,old,replace_once(old,'    const float id = (d != 0.0) ? 1.0/d : 0.0;',replacement))
