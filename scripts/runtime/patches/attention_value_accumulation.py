"""Pure scalar FA transform honoring existing ACC_TYPE for the PV accumulator."""
from build_native_workspace import replace_once


def patch_shader(text):
    changes=(
        ('shared FLOAT_TYPEV4 tmpshv4[tmpsh_size];','shared ACC_TYPEV4 tmpshv4[tmpsh_size];'),
        ('    FLOAT_TYPEV4 Of[rows_per_thread][HSV_per_thread / 4];','    ACC_TYPEV4 Of[rows_per_thread][HSV_per_thread / 4];'),
        ('            Of[r][d] = FLOAT_TYPEV4(0.0);','            Of[r][d] = ACC_TYPEV4(0.0);'),
        ('                Of[r][d] = FLOAT_TYPE(eMf[r]) * Of[r][d];','                Of[r][d] = ACC_TYPE(eMf[r]) * Of[r][d];'),
        ('                    Of[r][d] += FLOAT_TYPEV4(Pf[r] * Vf);','                    Of[r][d] += ACC_TYPEV4(Pf[r]) * ACC_TYPEV4(Vf);'),
        ('            Of[r][d] = FLOAT_TYPE(eMf) * Of[r][d];','            Of[r][d] = ACC_TYPE(eMf) * Of[r][d];'),
        ('                        Of[r][d] += FLOAT_TYPEV4(subgroupShuffleXor(vec4(Of[r][d]), s));','                        Of[r][d] += ACC_TYPEV4(subgroupShuffleXor(vec4(Of[r][d]), s));'),
        ('                    Of[r][d] *= FLOAT_TYPE(ms);','                    Of[r][d] *= ACC_TYPE(ms);'),
        ('            Of[r][d] *= FLOAT_TYPE(Lfrcp[r]);','            Of[r][d] *= ACC_TYPE(Lfrcp[r]);'),
        ('            Of[r][d] = clamp(Of[r][d], -FLOAT_TYPE_MAX, FLOAT_TYPE_MAX);','            Of[r][d] = clamp(Of[r][d], -ACC_TYPE(FLOAT_TYPE_MAX), ACC_TYPE(FLOAT_TYPE_MAX));'),
    )
    for old,new in changes:text=replace_once(text,old,new)
    # All column lanes reduce the same output. Only one may store each coordinate.
    text=replace_once(text,'                if (global_row < N) {\n                    uint32_t o_offset = HSV * p.ne1 *',
        '                if (global_row < N && col_tid == 0) {\n                    uint32_t o_offset = HSV * p.ne1 *')
    text=replace_once(text,'            if (i * Br + row < N) {\n                [[unroll]] for (uint32_t d = 0;',
        '            if (i * Br + row < N && col_tid == 0) {\n                [[unroll]] for (uint32_t d = 0;')
    for indent in (20,16):
        pad=' '*indent
        marker=pad+'[[unroll]] for (uint32_t d = 0; d < HSV_per_thread / 4; ++d) {\n'+pad+'    gqaStore(row, d * D_split + d_tid, Of[r][d], o_offset, iq2, N);\n'+pad+'}'
        replacement=pad+'if (col_tid == 0) {\n'+pad+'    [[unroll]] for (uint32_t d = 0; d < HSV_per_thread / 4; ++d) {\n'+pad+'        const uint offset=(iq2+row)*HSV/4+d*D_split+d_tid;\n'+pad+'        data_ov4[o_offset+offset]=D_TYPEV4(Of[r][d]);\n'+pad+'    }\n'+pad+'}'
        text=replace_once(text,marker,replacement)
    marker='                    perElemOpStoreCol0(row, 0u, ACC_TYPE(Lf[r]), o_offset, iq2, N);\n                    perElemOpStoreCol0(row, 0u, ACC_TYPE(Mf[r]), o_offset + p.ne1, iq2, N);'
    return replace_once(text,marker,'                    if (col_tid == 0 && d_tid == 0) {\n'+marker+'\n                    }')
