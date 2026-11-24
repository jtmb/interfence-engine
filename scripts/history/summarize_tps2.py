"""Summarize immutable owned experiment receipts without client-rate inflation."""
import datetime,json,pathlib,re
root=pathlib.Path(r'F:\Lean-AMD\evidence')
rows=[]
for path in sorted(root.glob('strata-tps2-*.json')):
    data=json.loads(path.read_text('utf-8-sig'))
    if not isinstance(data,dict) or not data.get('requests') or 'samples' not in data:continue
    samples=data['samples']
    engine_samples=[p for s in samples for p in s['processes'] if p['name'].lower()=='strata.exe']
    requests=[]
    seen_ids=set()
    for req in data['requests']:
        if not req.get('usage'):continue
        metrics=req.get('engine_metrics',{}).get('requests',[])
        match=next((m for m in metrics if m.get('output_tokens')==req['usage']['completion_tokens'] and m.get('prompt_tokens')==req['usage']['prompt_tokens']),{})
        try:verified=req['verification']['exit']==0 and json.loads(req['verification']['stdout'])['passed']
        except (KeyError,ValueError):verified=False
        recall=bool(req.get('recall')) and all(req['recall']) and req.get('ordered_retrieval_correct') is True
        natural_stop='stop' in req.get('finish_reasons',[])
        request_id=match.get('id')
        context_valid=127900<=req['usage']['prompt_tokens']<=130000 and req['usage']['total_tokens']<=131072
        eligible=verified and recall and context_valid and natural_stop and not req.get('reasoning_text') and data.get('reasoning_effort','none')=='none' and request_id and request_id not in seen_ids and match.get('decode_ms',0)>0
        seen_ids.add(request_id)
        requests.append(dict(request_id=request_id,prompt=req['usage']['prompt_tokens'],output=req['usage']['completion_tokens'],decode_ms=match.get('decode_ms'),decode_tps=match.get('decode_tok_s'),correct_coding_decode_tps=match.get('decode_tok_s') if eligible else None,ttft_s=req.get('ttft_s'),correct=verified,recall=recall,natural_stop=natural_stop,hit_rate=match.get('hit_rate'),pcie_share=match.get('pcie_share'),drafts_offered=match.get('drafts_offered'),drafts_accepted=match.get('drafts_accepted')))
    aggregate=sum(r['output'] for r in requests)*1000/sum(r['decode_ms'] for r in requests) if data['status']=='completed-measurement' and len(requests)==len(data['requests']) and requests and all(r['correct_coding_decode_tps'] is not None for r in requests) else None
    engine_log=root/f"strata-{data['label']}-engine.log"
    overlap_windows=[int(n) for n in re.findall(r'decode adapt overlap: (\d+) windows took swaps still landing',engine_log.read_text(errors='replace'))] if engine_log.exists() else []
    rows.append(dict(label=data['label'],status=data['status'],requests=requests,all_request_correct_decode_tps=aggregate,overlap_windows_cumulative=overlap_windows,engine_peak_ws_gib=max((p['rss'] for p in engine_samples),default=0)/2**30,engine_peak_private_gib=max((p['private'] for p in engine_samples),default=0)/2**30,min_available_gib=min((s['available'] for s in samples),default=0)/2**30,server_stopped=data.get('server_stopped'),children_after_unload=data.get('children_after_unload')))
result=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),rows=rows)
(root/'strata-tps2-summary.json').write_text(json.dumps(result,indent=2))
print(json.dumps(dict(path=str(root/'strata-tps2-summary.json'),runs=len(rows))))
