"""Natural follow-up after an independent failure; preserve the original result and full context."""
import hashlib,json,pathlib,subprocess,sys
import experiment as e
import qualify_runtime as q
def main():
    original=json.loads((e.EVIDENCE/'strata-runtime-accepted-cache.json').read_text())
    cfg=json.loads((e.ROOT/'strata-coder-uncensored-latest.json').read_text('utf-8-sig'))
    e.BASE=f'http://{cfg["host"]}:{cfg["port"]}';e.AUTH_HEADERS.update(Authorization='Bearer '+q.key())
    prompt=q.source_registry(original['records'],original['expected_keys'],'cache')
    assert hashlib.sha256(prompt.encode()).hexdigest()==original['promptSHA256']
    messages=[dict(role='user',content=prompt),dict(role='assistant',content=original['requests'][0]['text']),
              dict(role='user',content='The independent check failed: AssertionError: clock samples, put, 2. The specification requires exactly one clock sample for each public operation, including put. Correct the implementation and return the complete corrected Python code with CONTEXT_KEYS. No markdown or explanation.')]
    count=e.api('/v1/messages/count_tokens',dict(model='strata',messages=messages,reasoning_effort='none'))['input_tokens']
    result=dict(task='cache natural correction',original='strata-runtime-accepted-cache.json',counted_tokens=count,feedback='Independent clock-sample failure only; no oracle implementation or expected code supplied',status='running')
    receipt=e.EVIDENCE/'strata-runtime-accepted-cache-correction.json'
    if receipt.exists():raise ValueError('Preserve previous receipt')
    try:
        max_tokens=min(2400,131072-count-64)
        if max_tokens<1200:raise ValueError('Insufficient natural completion room')
        e.streaming(dict(model='strata',messages=messages,max_tokens=max_tokens,reasoning_effort='none',temperature=0,top_k=1,top_p=1,seed=42),result)
        code=q.safe_code(result['text']);path=e.ROOT/'accepted-cache-corrected.py';path.write_text(code)
        check=subprocess.run([sys.executable,'-B',str(e.ROOT/'verify_cache_independent.py'),str(path)],capture_output=True,text=True,timeout=30)
        result['verification']={'exit':check.returncode,'stdout':check.stdout,'stderr':check.stderr}
        result['recall']=[key in result['text'] for key in original['expected_keys']]
        result['metrics']=e.api('/metrics',timeout=5);result['status']='completed-correction'
    except Exception as ex:result.update(status='failed',error=repr(ex));raise
    finally:receipt.write_text(json.dumps(result,indent=2))
    print(json.dumps({k:v for k,v in result.items() if k not in ('text','metrics','chunks')}),flush=True)
if __name__=='__main__':main()
