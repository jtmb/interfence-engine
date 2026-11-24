"""Summarize completed private Strata screens without inference or raw answers."""
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(r'D:\Codex\strata\benchmarks\2026-11-01\2026-11-01_151912_qwen36-hauhaucs-q4m-mtp-screen')
DESTINATION = Path(__file__).resolve().parents[2]/'docs/benchmarks/results'


def read(path):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else {}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--since',default='2026-11-02_023710')
    a=p.parse_args()
    rows=[]
    for d in sorted(ROOT.glob('2026-11-02_*_strata-coder-*')):
        if d.name<a.since or not (d/'result.json').exists(): continue
        r=read(d/'result.json'); plan=read(d/'manifest.json')
        act=read(d/'action.json'); cleanup=read(d/'cleanup.json')
        measurements=read(d/'measurements.json') or []
        samples=r.get('samples',[])+([r['abort_sample']] if r.get('abort_sample') else [])
        extrema=r.get('host_extrema',{})
        row=dict(run_id=d.name,status=r['status'],reason=r.get('reason'),retired=r['retired'],
            spawn_attempted=r.get('spawn_attempted'),ownership_recorded=bool(r.get('ownership')),
            regeneration=plan['regeneration'],load_only=plan.get('load_only'),
            pageable_diagnostic=plan.get('pageable_fallback_diagnostic'),
            load_s=act.get('load_seconds'),loaded=act.get('loaded_health',{}).get('loaded'),
            unloaded=act.get('unloaded_health',{}).get('loaded'),context_capacity=plan['context_capacity'],
            input_target=plan.get('input_token_target'),input_counted=act.get('input_tokens_counted'),
            task_contract=plan.get('task_contract','frozen'),reasoning_effort=plan.get('reasoning_effort','none'),
            cache_budget=plan.get('uniform_expert_budget'),copied_expert_gib=plan.get('copied_expert_budget_gib',3.5),
            adapt_swaps=plan.get('adaptive_exchange_slots_per_half'),
            adapt_every=plan.get('adaptive_interval_windows'),
            unbuffered=plan.get('unbuffered_file_tier',False),file_release=plan.get('mapped_expert_page_release',False),
            pool_workers=plan.get('pool_workers'),ram_adapt=plan.get('ram_adapt'),
            no_pal_suballocation=not plan.get('pal_suballocation',True),replies=[])
        for m in measurements:
            metric=m.get('engine_request') or {}; verify=m.get('verification',{})
            read_tokens=metric.get('prompt_read',metric.get('prompt_tokens',0)-metric.get('reused',0))
            row['replies'].append(dict(position=m['i'],correct=m.get('correct'),
                raw_generated_tps=m.get('decode_tps'),prompt_tokens=metric.get('prompt_tokens'),
                output_tokens=metric.get('output_tokens'),prompt_read_tokens=read_tokens,
                prefill_tps=read_tokens*1000/metric['prompt_ms'] if metric.get('prompt_ms',0)>0 else None,
                ttft_s=m.get('ttft_s'),wall_s=m.get('wall_s'),reused_tokens=metric.get('reused'),
                natural_stop=m.get('finish_reasons')==['stop'],verifier_exit=verify.get('exit'),
                engine_rate_includes_reasoning=m.get('engine_rate_includes_reasoning',bool(m.get('reasoning_text'))),
                ordered_retrieval=m.get('ordered_retrieval_correct'),
                drafts_offered=metric.get('drafts_offered'),drafts_accepted=metric.get('drafts_accepted')))
        for name,field,unit in (('minimum_ram_gib','min_available_ram',2**30),
                ('minimum_commit_gib','min_commit_headroom',2**30),
                ('peak_gpu_dedicated_gib','peak_gpu_dedicated',2**30),
                ('peak_gpu_shared_mib','peak_gpu_shared',2**20)):
            row[name]=extrema[field]/unit if field in extrema else None
        row['shared_growth_mib']=(max(s['gpu_shared'] for s in samples)-samples[0]['gpu_shared'])/2**20 if samples else None
        row['new_errors_observed']=any(s.get('new_errors') for s in samples)
        row['cleanup']=cleanup
        rows.append(row)
    report=dict(date='2026-11-02',scope='Strata allocation fit and short/4K screens; no accepted TPS upgrade',
        decision='Installed profile unchanged; full-context and matched promotion gates remain open',
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        runs=rows,owned_scratch_removed_bytes=sum(r['cleanup'].get('removed_bytes',0) for r in rows),
        correct_replies=sum(m.get('correct') is True for r in rows for m in r['replies']),
        completed_replies=sum(len(r['replies']) for r in rows),correct_code_pooled_tps=None)
    path=DESTINATION/'2026-11-02_strata-allocation-fit-and-generation.summary.json'
    path.write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='runs'},indent=2))


if __name__=='__main__': main()
