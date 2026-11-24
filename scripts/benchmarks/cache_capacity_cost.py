"""Bounded layout arithmetic for lazy cache backing, never a fit/quality claim."""
U64=(1<<64)-1


def integer(value,name,maximum=U64):
    if type(value) is not int or not 0<value<=maximum:raise ValueError('Invalid '+name)
    return value


def multiply(a,b):
    if a>U64//b:raise ValueError('Cache byte cost exceeds uint64')
    return a*b


def align(value,alignment):
    if value>U64-(alignment-1):raise ValueError('Cache alignment exceeds uint64')
    return (value+alignment-1)//alignment*alignment


def estimate(layouts,occupied_envelope_cells,*,additional_cells=0):
    if type(occupied_envelope_cells) is not int or occupied_envelope_cells<0:
        raise ValueError('Explicit nonnegative occupied-cell envelope required')
    if type(additional_cells) is not int or additional_cells<0:raise ValueError('Invalid additional cache cells')
    if not isinstance(layouts,list) or not 1<=len(layouts)<=64:raise ValueError('Bounded cache layout metadata required')
    required=occupied_envelope_cells+additional_cells
    if required>U64:raise ValueError('Cache cell envelope exceeds uint64')
    rows=[];dense_total=backed_total=0
    for layout in layouts:
        if set(layout)!={'capacity_cells','row_bytes','storage_roots','read_padding_cells','allocation_alignment_bytes'}:
            raise ValueError('Cache layout fields differ')
        capacity=integer(layout['capacity_cells'],'capacity')
        row_bytes=integer(layout['row_bytes'],'row byte width')
        roots=integer(layout['storage_roots'],'storage-root count',1024)
        padding=integer(layout['read_padding_cells'],'cache read padding')
        alignment=integer(layout['allocation_alignment_bytes'],'allocation alignment')
        if padding&(padding-1) or alignment&(alignment-1) or capacity%padding or required>capacity:
            raise ValueError('Cache envelope/alignment does not fit unchanged capacity')
        covered=align(required,padding)
        dense=multiply(align(multiply(capacity,row_bytes),alignment),roots)
        backed=multiply(align(multiply(covered,row_bytes),alignment),roots) if covered else 0
        if dense_total>U64-dense or backed_total>U64-backed:raise ValueError('Aggregate cache bytes exceed uint64')
        dense_total+=dense;backed_total+=backed
        rows.append({**layout,'required_cells_with_additional':required,'padded_covered_cells':covered,
            'dense_layout_bytes':dense,'covered_layout_bytes':backed,'unused_layout_bytes':dense-backed})
    return {'scope':'Conditional byte-layout opportunity only, not observed allocation savings, admission or model acceptance',
        'layouts':rows,'dense_layout_bytes':dense_total,'covered_layout_bytes':backed_total,
        'unused_layout_bytes':dense_total-backed_total,'logical_capacity_reduced':False,
        'limits':'Caller must establish every actual read/write/state-I/O span and native alignment. Arbitrary occupied cells may require full backing; full occupancy saves nothing. Model/KV precision, shader math, guards and lifecycle are not changed by arithmetic.'}
