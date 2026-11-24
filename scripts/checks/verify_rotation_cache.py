"""Read native rotation graph evidence; never initialize a GPU or load a model."""
import math
import re

from verify_scheduler_cache import analyze_pair as analyze_scheduler_pair


def reference_rows(text,recipe):
    pattern=r'ROTATION_REFERENCE path=(full-builder|read-only) queries=(\d+) n_kv=(\d+) layers=(\d+) checks=(\d+) max_abs_error=(\S+) tolerance=(\S+)'
    rows=[]
    for match in re.finditer(pattern,text):
        path,count,n_kv,layers,checks,error,tolerance=match.groups()
        row=dict(path=path,queries=int(count),n_kv=int(n_kv),layers=int(layers),checks=int(checks),max_abs_error=float(error),tolerance=float(tolerance))
        if (row['layers']!=recipe['target_layers']+recipe['draft_layers'] or row['checks']!=row['queries']*row['layers']*recipe['head_width']*recipe['query_heads'] or
                row['tolerance']!=0.002 or not math.isfinite(row['max_abs_error']) or not 0<=row['max_abs_error']<=0.002):raise ValueError('Complete unchanged native rotation reference required')
        rows.append(row)
    if [(r['path'],r['queries'],r['n_kv']) for r in rows]!=[('full-builder',16,256),('read-only',4,256),('full-builder',1,65024),('read-only',4,65024),('read-only',4,256)]:
        raise ValueError('Actual builder/readonly/padded-prefix rotation coverage incomplete')
    if 'ROTATION_NUMERIC_FAILED' in text or 'ROTATION_PACKED_FAILED' in text:raise ValueError('Original rotation numeric/packed failure is not a pass')
    return rows


def analyze_pair(dense,sparse,recipe,*,report_nonisolated_native=False):
    result=analyze_scheduler_pair(dense,sparse,recipe,report_nonisolated_native=report_nonisolated_native,protocol='rotation-cache')
    result['state']='native_rotation_qualified_not_model_acceptance' if result['zero_observer_measurement_gate_passed'] else 'native_rotation_qualified_host_isolation_unqualified_not_model_acceptance'
    result['rotation_references']={mode:reference_rows((folder/'native.stderr.log').read_text(),recipe) for mode,folder in (('dense',dense),('sparse',sparse))}
    if any(sum(row['checks'] for row in rows)!=result['runs'][mode]['final']['reference_checks'] for mode,rows in result['rotation_references'].items()):raise ValueError('Native rotation counters differ from graph reference rows')
    result['limitations']=['No weights, recurrent/MTP inference, whole llama_context or HTTP request-owner integration.',
        'Real native build_attn/build_attn_mha and Hadamard operators; masks/data remain explicit synthetic inputs.',
        'Preserves the actual builder existing F32 attention accumulation, not the earlier direct flash-op default policy.',
        'Independent oracle rotates and CPU-quantizes/dequantizes Q8 cache data; it does not pretend rotated Q8 equals original unquantized data.',
        'Actual padded read spans256/65024/256 may commit most of the prefix despite only17 populated cells; backing is not shrunk on restore.',
        'Pre-submit cancellation and additive-reserve pressure refusal with failed-ubatch metadata cleanup, not GPU preemption or actual host exhaustion.',
        'No material live-model savings or sustained ejection-free inference qualification.']
    return result
