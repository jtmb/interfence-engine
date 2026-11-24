"""Summarize saved phase metadata without replaying inference or changing memory."""
import argparse
import json
from pathlib import Path


def analyze(observation):
    if observation.get('error') or not observation.get('worker_retired'):
        raise ValueError('Incomplete or unretired phase probe cannot establish residency/cost')
    frames=observation['frames']
    if [row['phase'] for row in frames]!=['before_request','first_token','after_request']:
        raise ValueError('Exactly one complete ordered request-phase set required')
    if any(not 0<=row['valid_sampled_pages']<=row['sampled_pages'] or row['sampled_pages']<=0 for row in frames):
        raise ValueError('Invalid sampled residency counts')
    phases=[]
    for name,first,last in (('prefill_to_first_token',frames[0],frames[1]),('decode_after_first_token',frames[1],frames[2])):
        seconds=last['at']-first['at']
        if seconds<=0:raise ValueError('Phase timestamps must progress')
        cpu=sum(last['cpu'][key]-first['cpu'][key] for key in ('user','system'))
        user=last['cpu']['user']-first['cpu']['user'];system=last['cpu']['system']-first['cpu']['system']
        faults=last['process_memory']['num_page_faults']-first['process_memory']['num_page_faults']
        if cpu<0 or faults<0:raise ValueError('Owned process counters reset')
        phases.append({'phase':name,'wall_seconds':seconds,'cpu_seconds':cpu,'mean_cpu_core_equivalents':cpu/seconds,
            'user_cpu_seconds':user,'system_cpu_seconds':system,
            'mean_user_cpu_core_equivalents':user/seconds,'mean_system_cpu_core_equivalents':system/seconds,
            'process_page_fault_delta_including_soft_faults':faults,
            'process_io_read_bytes_delta':last['io']['read_bytes']-first['io']['read_bytes'],
            'working_set_first_last_bytes':[first['process_memory']['wset'],last['process_memory']['wset']],
            'valid_sampled_cpu_tensor_pages_first_last':[first['valid_sampled_pages'],last['valid_sampled_pages']],
            'sampled_pages':first['sampled_pages']})
    return {'scope':'Instrumented finite CPU tensor-page sample and owned-process counters, not speed qualification',
        'selection':observation['selection'],'phases':phases,
        'sampled_cpu_tensor_residency_fractions':[row['valid_sampled_pages']/row['sampled_pages'] for row in frames],
        'target_memory_mutated':observation['target_memory_mutations'],
        'limitations':'Samples are not a full resident-byte census. Total faults include soft faults; process I-O does not independently classify mapped hard faults. No CPU/GPU kernel cost or physical VRAM migration is inferred.'}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('observation',type=Path);parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
    result=analyze(json.loads(args.observation.read_text(encoding='utf-8')))
    with args.output.open('x',encoding='utf-8') as stream:json.dump(result,stream,indent=2)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
