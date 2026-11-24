"""Read sparse object-ledger evidence; no native/GPU/model execution."""
import re


def analyze_ledger(text,expected_bytes):
    events=[];owned=peak=allocated=retired=0;device_maximum=None
    for line in text.splitlines():
        if not line.startswith('STRATA_SPARSE_BACKING '):continue
        tokens=line.split()[1:];fields={}
        for token in tokens:
            if not re.fullmatch(r'[a-z_]+=(?:[a-z]+|[0-9]+)',token):raise ValueError('Malformed sparse object-ledger evidence')
            key,value=token.split('=')
            if key in fields:raise ValueError('Duplicate sparse object-ledger field')
            fields[key]=value if key=='event' else int(value)
        event=fields.get('event')
        if event=='grow':
            if set(fields)!=set(('event','new_pages','new_objects','device_objects','object_limit','device_max','backed_bytes')):raise ValueError('Incomplete sparse growth event')
            pages=fields['new_pages'];objects=fields['new_objects'];maximum=fields['device_max'];limit=min(256,maximum//4)
            if (not 0<pages<=4096 or objects!=(pages+255)//256 or fields['object_limit']!=limit or
                    fields['device_objects']!=owned+objects or owned+objects>limit):raise ValueError('Sparse object admission/count differs from declared64KiB/16MiB policy')
            if device_maximum is not None and device_maximum!=maximum:raise ValueError('Device object capability changed')
            device_maximum=maximum;owned+=objects;peak=max(peak,owned);allocated+=pages*65536
        elif event=='retire':
            if set(fields)!=set(('event','freed_objects','device_objects','allocated_bytes')):raise ValueError('Incomplete sparse retirement event')
            freed=fields['freed_objects']
            if not 0<freed<=owned or fields['device_objects']!=owned-freed:raise ValueError('Sparse object retirement ledger mismatch')
            owned-=freed;retired+=fields['allocated_bytes']
        else:raise ValueError('Poisoned/unknown sparse event cannot qualify complete growth')
        events.append(fields)
    if not events or owned or allocated!=retired or allocated!=expected_bytes or not peak:
        raise ValueError('Exact sparse backing/aggregate object retirement incomplete')
    return dict(state='bounded_sparse_object_ledger_qualified_not_full_device_census',page_bytes=65536,max_allocation_bytes=16*2**20,
        advertised_device_object_maximum=device_maximum,sparse_owned_object_limit=min(256,device_maximum//4),peak_sparse_owned_objects=peak,
        final_sparse_owned_objects=owned,allocated_and_retired_bytes=allocated,growth_events=sum(e['event']=='grow' for e in events),
        events=events,limits='Counts sparse-owned allocations only, not other native/driver objects; advertised device maximum is not the observed earlier failure ceiling. No memory isolation or live-model acceptance.')
