"""Saved thread-PC metadata summaries; sampled instructions are not CPU stacks."""
from collections import Counter,defaultdict
from pathlib import PureWindowsPath


def analyze(observation):
    probe=observation['thread_pc_observation']
    if observation.get('error') or probe.get('error') or not probe.get('worker_retired'):
        raise ValueError('Complete retired thread-PC evidence required')
    if probe.get('capture_flags')!=0x180 or probe.get('context_flags')!=0x100001:
        raise ValueError('Unexpected native snapshot capture scope')
    frames=probe['frames']
    if not 2<=len(frames)<=80 or any(b['at']<=a['at'] for a,b in zip(frames,frames[1:])):
        raise ValueError('Finite progressing thread-PC window required')
    if any(not 0<row['capture_seconds']<=5 or not 0<len(row['threads'])<=256 for row in frames):
        raise ValueError('Incomplete or over-bound thread snapshot')
    previous={};threads={};all_pcs=Counter();active_pcs=Counter();modules=Counter()
    user_total=system_total=0
    for frame in frames:
        current={}
        for row in frame['threads']:
            key=(row['thread_id'],row['thread_created_ticks'])
            if key in current:raise ValueError('Duplicate native thread identity')
            current[key]=row
            name=PureWindowsPath(row['module']).name.lower() if row['module'] else 'unknown'
            pc=(name,row['module_offset']);all_pcs[pc]+=1;modules[name]+=1
            state=threads.setdefault(key,{'thread_id':key[0],'created_ticks':key[1],
                'observed_user_seconds':0.,'observed_system_seconds':0.,'active_intervals':0,'pcs':Counter()})
            state['pcs'][pc]+=1
            if key in previous:
                before=previous[key];user=row['user_ticks']-before['user_ticks'];system=row['system_ticks']-before['system_ticks']
                if min(user,system)<0:raise ValueError('Thread CPU counter reset')
                user_total+=user;system_total+=system
                state['observed_user_seconds']+=user/1e7;state['observed_system_seconds']+=system/1e7
                if user+system>0:state['active_intervals']+=1;active_pcs[pc]+=1
        previous=current
    seconds=frames[-1]['at']-frames[0]['at']
    def counts(counter):
        return [{'module':key[0],'module_offset':key[1],'observations':count} for key,count in counter.most_common()]
    ordered=[]
    for row in sorted(threads.values(),key=lambda row:row['observed_user_seconds']+row['observed_system_seconds'],reverse=True):
        row={**row,'pcs':counts(row['pcs'])};ordered.append(row)
    return {'scope':'Saved snapshot PCs and independent per-thread CPU-counter deltas, not CPU-weighted stacks or speed qualification',
        'snapshots':len(frames),'window_seconds':seconds,'snapshot_capture_seconds_sum':sum(row['capture_seconds'] for row in frames),
        'observed_thread_user_system_seconds':[user_total/1e7,system_total/1e7],
        'observed_mean_thread_user_system_cores':[user_total/1e7/seconds,system_total/1e7/seconds],
        'module_observation_counts':dict(modules.most_common()),'all_pc_counts':counts(all_pcs),
        'pc_counts_at_end_of_intervals_with_thread_cpu_growth':counts(active_pcs),'threads':ordered,
        'limitations':'Waiting threads are included. An interval-end PC does not attribute that interval CPU to the instruction. Missing/retired/new threads omit unmatched intervals. Module attribution is from a non-atomic start snapshot; no stack unwind or model data-page reads.'}
