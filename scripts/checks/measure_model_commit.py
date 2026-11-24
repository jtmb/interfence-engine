"""Explicit guarded current-model commit attribution; never change settings or goals."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import sys
import threading
import time

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import windows_memory_census as census
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from agentic9b_screen import ControllerAPI

ROOT=Path(r'D:\Codex\strata')


def save(path,data):
    with path.open('x') as stream:json.dump(data,stream,indent=2);stream.write('\n')


def admission_root(status, model, owner_root=ROOT):
    """Discover native admission ownership beside this load's advertised output."""
    guard=status.get('load_memory_guard') or {}
    report=guard.get('report')
    if guard.get('model')!=model or not report:return None
    path=Path(report).resolve()
    if path.name!='result.json' or not path.is_relative_to(owner_root.resolve()):
        raise ValueError('Advertised guard output escaped the owned runtime root')
    return path.parent.parent


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,required=True)
    parser.add_argument('--run',action='store_true',help='Explicitly authorize this declared guarded functional measurement')
    args=parser.parse_args();work=args.output_dir.resolve()
    if not work.is_relative_to((ROOT/'model-setup').resolve()) or not (work/'declaration.json').is_file():
        raise ValueError('Predeclared owned output root required')
    if not args.run:raise ValueError('No model action without explicit --run and current user authority')
    api=ControllerAPI();before=api.request('GET','/v1/status');bench=api.request('GET','/v1/benchmarks')
    if before['loaded'] or before['transition'] or before['retiring'] or before['activity']['in_flight']:
        raise RuntimeError('Existing model/work preserved; measurement requires an idle unloaded boundary')
    if bench['job'] is not None or bench['setup']['state']!='idle':raise RuntimeError('Benchmark/setup preserved')
    owner=json.loads((ROOT/'runtime/owner.json').read_text(encoding='utf-8-sig'));controller=psutil.Process(owner['pid'])
    if not any(Path(arg).name=='model_controller.py' for arg in controller.cmdline()):
        raise RuntimeError('Controller owner identity unavailable')
    model=before['model'];dispatched_at=time.time();started=time.monotonic();loaded={};reader=None;identity=None;worker=None;snapshots=[]
    admission_roots=set()
    record=dict(observed_at=datetime.datetime.now(datetime.timezone.utc).isoformat(),model=model,
        model_settings_changed=False,goal_actions=False,state='admitting',baseline_status=before)
    save(work/'original-load-dispatched.json',dict(observed_at=record['observed_at'],model=model,
        reason='New persistent/private-region attribution of original backend, not a passing-check replay or TPS comparison',dispatched_once=True))
    def load():
        try:loaded['response']=api.request('POST','/v1/load',{'model':model,'only_if_unloaded':True},timeout=150)
        except BaseException as error:loaded['error']=str(error)
    def capture(label, driver=False):
        data=reader.snapshot();data['label']=label
        if driver:data['gpu_process_memory']=census.gpu_process_memory(identity)
        path=work/f'census-{len(snapshots):02}-{label}.json';save(path,data)
        summary={'path':str(path),'label':label,'private_before_bytes':data['process_memory_before']['private'],
            'private_after_bytes':data['process_memory_after']['private'],'complete':data['complete'],
            'allocation_charge_sum_bytes':data['summary']['allocation_charge_sum_bytes'],
            'committed_virtual_extent_bytes':data['summary']['committed_virtual_extent_bytes'],
            'allocations_with_unknown_charge':data['summary']['allocations_with_unknown_charge']}
        snapshots.append(summary)
        return summary
    try:
        worker=threading.Thread(target=load,daemon=True);worker.start();last_capture=-100.;last_private=0
        while worker.is_alive():
            if time.monotonic()-started>155:raise TimeoutError('Bounded original load did not finish')
            if reader is None:
                matches=[]
                status=api.request('GET','/v1/status')
                location=admission_root(status,model)
                if location:admission_roots.add(location)
                markers=[p for location in admission_roots for p in location.glob('*-managed-admission.json')]
                for marker in markers:
                    try:entry=json.loads(marker.read_text())
                    except (OSError,ValueError):continue
                    owned=entry.get('process') or {}
                    if entry.get('state')=='admitted' and entry.get('model')==model and owned.get('created',0)>=dispatched_at-1:
                        matches.append(owned)
                if len(matches)>1:raise RuntimeError('Ambiguous native ownership records')
                if matches:
                    identity=matches[0]
                    if census.verify_identity(identity).ppid()!=controller.pid:raise RuntimeError('Native process has another controller parent')
                    reader=census.WindowsMemoryCensus(identity);record['native_identity']=identity
            if reader is not None:
                now=time.monotonic();private=psutil.Process(identity['pid']).memory_info().private
                if len(snapshots)<8 and now-last_capture>=2 and (not snapshots or abs(private-last_private)>=512*2**20):
                    capture('loading');last_capture=now;last_private=private
            time.sleep(.25) # Internal bounded observation, never a keepalive/inference request.
        worker.join();record['load_result']=loaded
        if 'error' in loaded:raise RuntimeError(loaded['error'])
        status=api.request('GET','/v1/status')
        if not status['loaded'] or status['loaded_model']!=model or reader is None:raise RuntimeError('Owned original model readiness/identity not established')
        record['ready_status']=status;record['ready_elapsed_seconds']=time.monotonic()-started
        capture('ready',driver=True)
        prompt='Return JSON with keys "sum" and "sum_of_squares" for all integers from1 through37 inclusive.'
        expected={'sum':sum(range(1,38)),'sum_of_squares':sum(n*n for n in range(1,38))}
        response=api.request('POST','/v1/chat/completions',{'model':model,'messages':[{'role':'user','content':prompt}],
            'stream':False,'max_tokens':8192},timeout=180)
        save(work/'original-functional-reply.json',response)
        choice=response['choices'][0];content=choice['message'].get('content') or '';objects=[]
        for pos,char in enumerate(content):
            if char=='{':
                try:objects.append(json.JSONDecoder().raw_decode(content[pos:])[0])
                except ValueError:pass
        correct=choice.get('finish_reason')=='stop' and expected in objects
        record['functional_reply']={'correct':correct,'finish_reason':choice.get('finish_reason'),
            'usage':response.get('usage'),'response_id':response.get('id'),'timings':response.get('timings'),
            'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest()}
        capture('after-inference',driver=True)
        if not correct:raise RuntimeError('Original functional reply did not pass independent natural-stop/arithmetic check')
        record['state']='attribution_observed_not_sustained_acceptance'
    except BaseException as error:
        record.update(state='failed',error=str(error))
    finally:
        if reader:reader.close()
        current=api.request('GET','/v1/status')
        # Do not unload a pre-existing/replaced process or an active request.
        if identity is not None and current['loaded'] and current['loaded_model']==model and current['activity']['in_flight']==0:
            marker_records=[]
            for marker in (p for location in admission_roots for p in location.glob('*-managed-admission.json')):
                try:marker_records.append(json.loads(marker.read_text()).get('process'))
                except (OSError,ValueError):pass
            if identity in marker_records:
                census.verify_identity(identity);unloaded=api.request('POST','/v1/unload',{},timeout=90)
                record['owned_model_unloaded']=unloaded.get('loaded') is False
        final=api.request('GET','/v1/status');guard=final.get('load_memory_guard') or {};path=Path(guard['report']) if guard.get('report') else None
        if path and path.is_file():
            raw=path.read_bytes();report=json.loads(raw);record['guard_report']=str(path);record['guard_report_sha256']=hashlib.sha256(raw).hexdigest()
            record['guard_report_matches_owned_process']=identity is not None and report.get('ownership')==identity
            if record['guard_report_matches_owned_process']:
                record['guard_outcome']={k:report.get(k) for k in ('status','reason','retired','telemetry_worker_retired','action_worker_retired','host_extrema')}
            else:
                record['guard_outcome']={'unavailable':'Report does not identify this measurement process; do not reuse an older success/failure.'}
        record.update(elapsed_seconds=time.monotonic()-started,snapshots=snapshots,final_status=final,
            sustained_inference_acceptance=False,persistent_allocation_ownership_not_guessed=True)
        save(work/'original-attribution-result.json',record)
    print(json.dumps({k:v for k,v in record.items() if k not in ('baseline_status','ready_status','final_status','native_identity')},indent=2))
    if record['state']!='attribution_observed_not_sustained_acceptance':raise SystemExit(1)


if __name__=='__main__':main()
