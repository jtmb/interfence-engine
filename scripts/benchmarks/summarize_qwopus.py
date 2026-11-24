"""Sanitize all Qwopus screens; preserve failures and distinguish occupied context."""
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import qwen36_allocation_guard as g


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quant',choices=tuple(g.QWOPUS_QUANTS),default='q4km')
    args=parser.parse_args();artifact=g.QWOPUS_QUANTS[args.quant]
    rows=[]
    incomplete=[]
    for folder in sorted(g.ROOT.glob('*_qwopus-'+args.quant+'*')):
        if not folder.is_dir():continue
        path=folder/'result.json'
        if not path.exists():
            incomplete.append({'run':folder.name,'status':'no_final_guard_receipt','interrupted':(folder/'interrupted.json').exists()})
            continue
        d=json.loads(path.read_text());p=d['plan'];folder=path.parent
        m=json.loads((folder/'measurements.json').read_text()) if (folder/'measurements.json').exists() else []
        valid=(d['status']=='bounded_inference_completed' and d.get('retired') is True and not d.get('retirement_error')
            and len(m)==p['screen_request']['repeats'] and all(x.get('correct') is True and x.get('finish')=='stop' for x in m))
        measurements=[]
        for x in m:
            t=x['timings'];measurements.append({
                'repeat':x['repeat'],'input_tokens':x.get('usage',{}).get('prompt_tokens',t.get('prompt_n')),
                'output_tokens':t.get('predicted_n'),'decode_tps':t.get('predicted_per_second'),
                'prefill_tps':t.get('prompt_per_second'),'first_token_seconds':x.get('ttft_seconds'),
                'task_seconds':x['wall_seconds'],'correct':x.get('correct'),'ordered_retrieval':x.get('ordered_retrieval_correct'),
                'finish':x.get('finish'),'draft_tokens':t.get('draft_n'),'accepted_draft_tokens':t.get('draft_n_accepted'),
                'prompt_sha256':x['prompt_sha256'],'includes_reasoning':x.get('engine_rate_includes_reasoning',False),
                'cache_erase':x.get('cache_erase')})
        seconds=sum(x['timings']['predicted_ms']/1000 for x in m)
        pooled=sum(x['timings']['predicted_n']-1 for x in m)/seconds if valid and seconds else None
        includes_reasoning=any(x.get('engine_rate_includes_reasoning',False) for x in m)
        samples=d.get('samples',[]);ext=d.get('host_extrema',{})
        min_ram=min([s['available_ram'] for s in samples]+([ext['min_available_ram']] if 'min_available_ram' in ext else []),default=None)
        min_commit=min([s['commit_limit']-s['committed'] for s in samples]+([ext['min_commit_headroom']] if 'min_commit_headroom' in ext else []),default=None)
        max_gpu=max([s['gpu_dedicated'] for s in samples]+[ext.get('peak_gpu_dedicated',0)])
        max_shared=max([s['gpu_shared'] for s in samples]+[ext.get('peak_gpu_shared',0)])
        rows.append({'run':folder.name,'status':d['status'],'stop_reason':d.get('reason'),
            'retired':d.get('retired'),'retirement_error':d.get('retirement_error'),
            'mode':p['screen_request']['mode'],'requested_occupied_tokens':p['screen_request']['occupied_depth_requested'],
            'diagnostic_cache_erase_between_replies':p['screen_request'].get('erase_between',False),
            'configured_context':131072,'gpu_layers':p['gpu_layers'],'cpu_ffn_layers':p['cpu_ffn_layers'],
            'cpu_ffn_mode':p.get('cpu_ffn_mode','all'),
            'mtp_max':p['draft_max'],'draft_p_min':p.get('draft_p_min',0.),'threads':p['threads'],'batch_threads':p.get('batch_threads',p['threads']),
            'cpu_affinity':p.get('cpu_affinity','none'),
            'no_op_offload':p.get('no_op_offload',False),
            'ubatch':p['ubatch'],'repack':p.get('cpu_repack',False),'backend_sampling':p.get('backend_sampling',False),
            'model_quant':p['model']['quantization'],'target_KV':p.get('target_kv','q8_0'),'draft_KV':p.get('draft_kv','q8_0'),
            'target_V':p.get('target_kv_v',p.get('target_kv','q8_0')),'draft_V':p.get('draft_kv_v',p.get('draft_kv','q8_0')),
            'cache_device':'GPU' if p.get('kv_gpu',True) else 'CPU','load_seconds':d.get('ready_seconds'),
            'all_requested_replies_correct':valid,'pooled_engine_decode_tps':pooled,
            'pooled_correct_decode_tps':None if includes_reasoning else pooled,
            'engine_rate_includes_reasoning':includes_reasoning,
            'resource_extrema':{'min_available_ram_bytes':min_ram,'min_commit_headroom_bytes':min_commit,
                'peak_dedicated_gpu_bytes':max_gpu,'peak_shared_gpu_bytes':max_shared,
                'min_gpu_free_bytes':min(s['gpu_total']-s['gpu_dedicated'] for s in samples) if samples else None},
            'new_error_samples':sum(bool(s.get('new_errors')) for s in samples),
            'allocations':d.get('allocations'),'measurements':measurements})
    output=Path(__file__).resolve().parents[2]/('docs/benchmarks/results/2026-11-02_qwopus-coder-flash-'+args.quant+'-128k-mtp.summary.json')
    result={'artifact':{'path':artifact[0],'bytes':artifact[1],
        'sha256':artifact[2],'integrated_nextn_blocks':1},'screens':len(rows),'incomplete_runs':incomplete,
        'responses':sum(len(r['measurements']) for r in rows),'target_generated_tps':[30,35],'accepted_upgrade':False,
        'scope':'Exploratory Qwopus setup; no interleaved quality or speed promotion','runs':rows}
    output.write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(json.dumps({'summary':str(output),'screens':len(rows),'responses':result['responses']}))


if __name__=='__main__':main()
