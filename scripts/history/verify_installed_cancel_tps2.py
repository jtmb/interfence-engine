"""Cancel only our authenticated stream, verify a new cancellation and a correct retry."""
import json,pathlib,sys,time,urllib.request
import experiment as e
import qualify_runtime as q

label=sys.argv[1]
if not e.re.fullmatch('tps2-installed-[a-z0-9-]+',label):raise ValueError('Invalid label')
receipt=e.EVIDENCE/f'strata-{label}-cancel-retry.json'
if receipt.exists():raise ValueError('Preserve existing cancellation receipt')
cfg=json.loads((e.ROOT/'strata-coder-uncensored-latest.json').read_text('utf-8-sig'))
e.BASE=f'http://{cfg["host"]}:{cfg["port"]}'
e.AUTH_HEADERS['Authorization']='Bearer '+q.key()
health=e.api('/health')
if not health.get('loaded') or not health.get('api_key') or health.get('model')!=cfg['model_name']:raise RuntimeError('Expected installed profile is not loaded/authenticated')
if e.api('/v1/status').get('activity',{}).get('in_flight')!=0:raise RuntimeError('Preserve an already active request')
before={r['id'] for r in e.api('/metrics').get('requests',[])}
result=dict(label=label,utc=e.datetime.datetime.now(e.datetime.timezone.utc).isoformat(),installedAuthenticatedEndpoint=True,passed=False)
try:
    body=dict(model='strata',messages=[dict(role='user',content='Write a Python module with 200 distinct pure numeric helper functions, with a docstring and complete implementation for each.')],max_tokens=4096,reasoning_effort='none',temperature=0,stream=True)
    req=urllib.request.Request(e.BASE+'/v1/chat/completions',data=json.dumps(body).encode(),headers=e.AUTH_HEADERS)
    start=time.perf_counter();seen=0
    with urllib.request.urlopen(req,timeout=180) as response:
        for line in response:
            if line.startswith(b'data: ') and b'content' in line:
                seen+=1
                if seen>=12:break
    result.update(disconnectedAfterContentChunks=seen,cancelWallS=time.perf_counter()-start)
    if seen<12:raise RuntimeError('Cancellation stream ended before its reviewed disconnect point')
    retry={}
    e.streaming(dict(model='strata',messages=[dict(role='user',content='Return only the integer result of 17*19.')],max_tokens=32,reasoning_effort='none',temperature=0),retry)
    result['retry']=retry
    result['newEngineRequests']=[r for r in e.api('/metrics').get('requests',[]) if r['id'] not in before]
    result['newCancellationObserved']=any(r.get('finish') in ('cancel','disconnect') and 0<r.get('engine_generated',0)<body['max_tokens'] for r in result['newEngineRequests'])
    result['activityAfterRetry']=e.api('/v1/status').get('activity',{})
    result['passed']=retry['text'].strip()=='323' and result['newCancellationObserved'] and result['activityAfterRetry'].get('in_flight')==0
    if not result['passed']:raise RuntimeError('Authenticated cancellation/retry gate failed')
except Exception as ex:
    result['error']=repr(ex);raise
finally:
    receipt.write_text(json.dumps(result,indent=2))
print(json.dumps(dict(passed=result['passed'],chunks=seen,newCancellationObserved=result['newCancellationObserved'],retry=retry['text'].strip())))
