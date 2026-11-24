"""Parse complete saved Vulkan logger frames; never infer normal-wall fractions."""
from collections import defaultdict
from decimal import Decimal,InvalidOperation
import re

NUMBER=r'[+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?'
ROW=re.compile(r'^(?P<label>.+): (?P<count>\d+) x (?P<average>'+NUMBER+r') us = (?P<total>'+NUMBER+r') us(?: \([^\n]*\))?$')
TOTAL=re.compile(r'^Total time: ('+NUMBER+r') us\.$')


def display_interval(token):
    try:value=Decimal(token)
    except InvalidOperation as error:raise ValueError('Invalid native display value') from error
    if not value.is_finite() or value<0:raise ValueError('Invalid native timing')
    half=Decimal(10)**value.as_tuple().exponent/2
    return value,max(Decimal(0),value-half),value+half


def parse(text):
    if len(text.encode('utf-8'))>8*2**20:raise ValueError('Saved GPU timing log exceeds8MiB bound')
    frames=[];current=None;groups=defaultdict(lambda:{'records':0,'microseconds':Decimal(0)})
    for line_number,line in enumerate(text.splitlines(),1):
        if line.strip()=='Vulkan Timings:':
            if current is not None:raise ValueError('Previous Vulkan timing frame is incomplete')
            current={'line':line_number,'rows':[]};continue
        if current is None:continue
        match=TOTAL.fullmatch(line.strip())
        if match:
            total,lower,upper=display_interval(match[1]);rows=current['rows']
            if not rows or total<=0:raise ValueError('Empty/nonpositive Vulkan timing frame')
            row_lower=sum(row['lower'] for row in rows);row_upper=sum(row['upper'] for row in rows)
            if row_lower>upper or row_upper<lower:raise ValueError('Vulkan row sum differs beyond printed-value rounding')
            current.update(total_microseconds=float(total),rows=[{key:value for key,value in row.items() if key not in ('lower','upper')} for row in rows])
            frames.append(current);current=None
            if len(frames)>2048:raise ValueError('GPU timing frame bound exceeded')
            continue
        match=ROW.fullmatch(line.strip())
        if match:
            count=int(match['count']);total,lower,upper=display_interval(match['total'])
            if count<=0:raise ValueError('Nonpositive native timing count')
            display_interval(match['average']);label=match['label']
            if label not in groups and len(groups)>=4096:raise ValueError('GPU timing operation-group bound exceeded')
            groups[label]['records']+=count;groups[label]['microseconds']+=total
            current['rows'].append({'label':label,'records':count,'microseconds':float(total),'lower':lower,'upper':upper})
            continue
        if not line.strip() or re.match(r'^\d+\.\d+\.\d+\.\d+ [A-Z] ',line):continue
        raise ValueError('Unrecognized or interleaved Vulkan frame line '+str(line_number))
    if current is not None:raise ValueError('Final Vulkan timing frame is truncated')
    if not frames:raise ValueError('No complete Vulkan timestamp frames')
    total=sum(row['microseconds'] for row in groups.values())
    ordered=sorted(groups.items(),key=lambda item:item[1]['microseconds'],reverse=True)
    return {'scope':'Instrumented concurrent GPU operation/group intervals, including logger synchronization; not normal wall fractions or speed acceptance',
        'complete_frames':len(frames),'reported_group_microseconds':float(total),
        'groups':[{'label':label,'records':row['records'],'microseconds':float(row['microseconds']),
            'fraction_of_reported_gpu_group_time':float(row['microseconds']/total)} for label,row in ordered],
        'frames':frames,'limitations':'Frames can span load/prefill/decode and multiple contexts. Fused/concurrent groups are not individually attributed kernels. CPU work, transfers and overlapping wall-time costs are not inferred from these fractions.'}
