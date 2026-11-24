"""Read saved synthetic attention traces; never load GGML, Vulkan or a model."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re

TOLERANCE=0.002
WIDTH=64
BATCH=4
HEADS=2
TRACE=re.compile(r'^Q8_ATTN_REFERENCE b=(\d+) h=(\d+) c=(\d+) actual=(\S+) expected=(\S+) '
    r'abs_error=(\S+) materialized_q8=(\S+) materialized_f32=(\S+)$')


def input_value(which,row,column):
    return 127/64 if column%32==0 else ((row*31+column*7+which*19)%253-126)/64


def reference_values():
    values={}
    for b in range(BATCH):
        for h in range(HEADS):
            q=[((((h*BATCH+b)*WIDTH+c)*3)%29-14)/128 for c in range(WIDTH)]
            logits=[sum(input_value(0,r,c)*q[c] for c in range(WIDTH))*0.125 for r in range(12+b)]
            weights=[math.exp(v-max(logits)) for v in logits];total=sum(weights)
            for c in range(WIDTH):
                samples=[input_value(1,r,c) for r in range(12+b)]
                values[b,h,c]=(sum(w*v for w,v in zip(weights,samples))/total,min(samples),max(samples))
    return values


def analyze_trace(text):
    expected=reference_values();rows={}
    for line in text.splitlines():
        if not line.startswith('Q8_ATTN_REFERENCE '):continue
        match=TRACE.fullmatch(line)
        if not match:raise ValueError('Incomplete typed attention diagnostic line')
        parts=match.groups();key=tuple(map(int,parts[:3]))
        if key not in expected or key in rows:raise ValueError('Unknown or duplicate attention scalar')
        values=list(map(float,parts[3:]))
        if not all(math.isfinite(v) for v in values):raise ValueError('Nonfinite diagnostic scalar; retain original failure')
        actual,reference,error,q8,f32=values
        # The native diagnostic prints actual/error with9 significant digits.
        # This is a display-rounding allowance, NOT the numeric acceptance gate.
        display_rounding=1e-8*max(1,abs(actual),error)
        if abs(reference-expected[key][0])>1e-9 or abs(error-abs(actual-reference))>display_rounding:
            raise ValueError('Saved oracle/error does not reproduce independently')
        rows[key]=(actual,q8,f32)
    if set(rows)!=set(expected):raise ValueError('All512 distinct scalars required; missing is not a pass')
    summary={}
    for index,name in enumerate(('padded_Q8','materialized_Q8','materialized_F32')):
        errors=[abs(rows[k][index]-v[0]) for k,v in expected.items()]
        outside=sum(not lo-TOLERANCE<=rows[k][index]<=hi+TOLERANCE for k,(_,lo,hi) in expected.items())
        summary[name]=dict(scalars=512,failed_absolute_tolerance=sum(e>TOLERANCE for e in errors),
            max_absolute_error=max(errors),outside_componentwise_V_convex_hull=outside,
            independent_reference_passed=all(e<=TOLERANCE for e in errors))
    return dict(absolute_tolerance=TOLERANCE,independent_oracle_reproduced=True,paths=summary,
        sparse_executed=False,model_acceptance=False,
        diagnosis='Dense native attention gate failed, including materialized F32 control. This excludes sparse backing/quantized storage/stride as sole explanations for this fixture; root cause remains unestablished.',
        limitations=['Synthetic dimensions/input only; not proof all model attention is wrong or a cause of RAM/commit ejections.',
            'Controls share a GPU backend, query/mask and fixture graph. A shared fixture, graph-state, codegen or native-kernel error remains possible.',
            'Do not loosen tolerance, omit the failed path, claim Q8 lifecycle acceptance or spend a full-model load on this failure.'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('trace',type=Path);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();raw=args.trace.read_bytes();result=analyze_trace(raw.decode())
    result.update(source=str(args.trace),source_sha256=hashlib.sha256(raw).hexdigest())
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
