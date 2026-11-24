"""Read saved native allocation announcements only; never load a model or driver."""
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re

ANNOUNCEMENT=re.compile(r'\b(?P<owner>[A-Za-z_][A-Za-z_0-9]*):\s+'
    r'(?P<backend>\S+)\s+(?P<kind>.+?)\s+buffer size\s*=\s*'
    r'(?P<size>[0-9]+(?:\.[0-9]+)?)\s+MiB\b')


def parse_announcements(text):
    rows=[]
    for number,line in enumerate(text.splitlines(),1):
        match=ANNOUNCEMENT.search(line)
        if match:
            data=match.groupdict()
            rows.append(dict(line=number,owner=data['owner'],backend=data['backend'],
                kind=data['kind'].strip(),reported_MiB=data['size'],
                approximate_announced_bytes=int(Decimal(data['size'])*2**20)))
    if not rows:raise ValueError('No native allocation announcements; footprint is unknown')
    maxima={}
    for row in rows:
        key=(row['kind'],row['backend'])
        if key not in maxima or row['approximate_announced_bytes']>maxima[key]['approximate_announced_bytes']:
            maxima[key]=row
    return dict(announcements=rows,max_announced_by_kind_and_backend=list(maxima.values()),
        limitations=[
            'Rounded native announcements are not Windows commit attribution, exact live allocations or a real-model region census.',
            'Repeated reservation announcements may refer to the same buffers. They are retained, not summed.',
            'Context ownership cannot be inferred safely from interleaved log order; no aggregate live footprint is invented.',
            'Mapped virtual extent, private commitment and GPU commitment can overlap; do not add them.'])


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('native_log',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();raw=args.native_log.read_bytes();result=parse_announcements(raw.decode(errors='replace'))
    result.update(source=str(args.native_log),source_sha256=hashlib.sha256(raw).hexdigest())
    with args.output.open('x') as stream:json.dump(result,stream,indent=2);stream.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k!='announcements'},indent=2))


if __name__=='__main__':main()
