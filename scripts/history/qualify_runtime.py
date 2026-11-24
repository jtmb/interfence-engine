"""Authenticate using the existing DPAPI key; test installed native service without changing security."""
import ast, ctypes, hashlib, json, os, pathlib, re, subprocess, sys, threading, time
from ctypes import wintypes
import psutil
import experiment as e
class Blob(ctypes.Structure):_fields_=[('size',wintypes.DWORD),('data',ctypes.POINTER(ctypes.c_ubyte))]
def key():
    protected=(pathlib.Path(os.environ['LOCALAPPDATA'])/'Strata/uncensored-api-key.dpapi').read_bytes()
    buf=(ctypes.c_ubyte*len(protected)).from_buffer_copy(protected);src=Blob(len(protected),buf);out=Blob()
    crypt=ctypes.WinDLL('crypt32',use_last_error=True);kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    crypt.CryptUnprotectData.argtypes=[ctypes.POINTER(Blob),ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(Blob)]
    kernel.LocalFree.argtypes=[ctypes.c_void_p];kernel.LocalFree.restype=ctypes.c_void_p
    if not crypt.CryptUnprotectData(ctypes.byref(src),None,None,None,None,0,ctypes.byref(out)):raise ctypes.WinError(ctypes.get_last_error())
    try:return ctypes.string_at(out.data,out.size).decode()
    finally:kernel.LocalFree(out.data)

TASKS={
'graph':'''Write only complete Python code, no markdown, defining shortest_paths(graph, source) and topological_sort(graph).
shortest_paths takes a dict mapping strings to lists of (neighbor, nonnegative integer weight) pairs. Include vertices that appear only as neighbors. Return distances for reachable vertices only, including source at zero even if absent from graph. Reject any negative edge anywhere with ValueError, even if unreachable from source. Preserve inputs.
topological_sort takes a dict mapping strings to lists of neighbor strings. Include vertices appearing only as neighbors. Return the lexicographically smallest valid topological ordering; duplicate edges must work. Raise ValueError for any cycle, including a self-loop. Empty input returns []. Preserve inputs. No examples or explanations.''',
'cache':'''Write only complete Python code, no markdown, defining LRUCache(capacity) and ExpiringLRUCache(capacity, ttl, clock).
Both expose get(key, default=None), put(key, value), pop(key, default=None), __contains__, __len__, clear. Positive integer capacity required; otherwise ValueError. get and put refresh access recency; contains, pop and len do not. Exceeding capacity evicts least recently used live entry. Do not treat stored None as missing.
ExpiringLRUCache uses the injected zero-argument clock. A finite positive ttl is required; otherwise ValueError. put sets or renews expiry to now+ttl, get never renews it. Expiry is inclusive: expired when now>=expiry. Every get/put/pop/contains/len operation samples the clock exactly once and purges ALL expired entries before doing its operation, regardless of access order. Preserve live recency when purging. clear empties it. No examples or explanations.'''
}
def source_registry(n,keys,task):
    lines=['Read this synthetic source registry; preserve its three CONTEXT_KEY constants.']
    for j in range(n):
        if j in (1,n//2,n-2):
            k=(1,n//2,n-2).index(j);lines.append(f'CONTEXT_KEY_{k+1} = "{keys[k]}"')
        lines.append(f'def registry_{j:06d}(x):\n    """Entry {j}: validate input and preserve ordinary request order."""\n    return (x + {j%997}) % {j%43+1}\n')
    return '\n'.join(lines)+'\n\n'+TASKS[task]+'\nAlso include CONTEXT_KEYS as a tuple of the three exact strings at CONTEXT_KEY_1, CONTEXT_KEY_2, CONTEXT_KEY_3 in order.'
def safe_code(text):
    code=re.sub(r'^```(?:python)?\s*|\s*```$', '',text.strip());tree=ast.parse(code)
    for node in ast.walk(tree):
        if isinstance(node,(ast.Import,ast.ImportFrom)):
            names=[x.name for x in node.names] if isinstance(node,ast.Import) else [node.module]
            if any(x not in ('heapq','collections','math') for x in names):raise ValueError('Unexpected import')
        if isinstance(node,ast.Name) and (node.id.startswith('__') or node.id in ('eval','exec','open','compile','globals','locals','input','breakpoint','vars','getattr','setattr','delattr')):raise ValueError('Unexpected executable authority')
        if isinstance(node,ast.Attribute) and node.attr.startswith('__'):raise ValueError('Dunder attribute forbidden')
    return code
def main():
    label=sys.argv[1];task=sys.argv[2]
    if not re.fullmatch('[a-z0-9-]+',label):raise ValueError('Bad label')
    receipt=e.EVIDENCE/f'strata-runtime-{label}.json'
    if receipt.exists():raise ValueError('Refuse evidence overwrite')
    cfg=json.loads((e.ROOT/'strata-coder-uncensored-latest.json').read_text('utf-8-sig'))
    e.BASE=f'http://{cfg["host"]}:{cfg["port"]}';e.AUTH_HEADERS.update(Authorization='Bearer '+key())
    ref=json.loads((e.EVIDENCE/'strata-candidate052-near128k.json').read_text());keys=ref['expected_keys']
    lo,hi=2700,2900;best=None
    while lo<=hi:
        n=(lo+hi)//2;prompt=source_registry(n,keys,task)
        count=e.api('/v1/messages/count_tokens',dict(model='strata',messages=[dict(role='user',content=prompt)],reasoning_effort='none'))['input_tokens']
        if count<=128000:best=(prompt,n,count);lo=n+1
        else:hi=n-1
    prompt,n,count=best
    if count<127900:raise ValueError('Insufficient occupied context')
    result=dict(label=label,task=task,counted_tokens=count,records=n,expected_keys=keys,promptSHA256=hashlib.sha256(prompt.encode()).hexdigest(),status='running',requests=[],samples=[],health=e.api('/health'))
    receipt.write_text(json.dumps(result,indent=2));stop=threading.Event()
    def monitor():
        while not stop.wait(1):
            sample={'t':time.time(),'available':psutil.virtual_memory().available,'engines':[]}
            for p in psutil.process_iter(['name','exe','pid']):
                if p.info['exe'] and p.info['exe'].lower()==cfg['exe'].lower():
                    m=p.memory_info();io=p.io_counters();sample['engines'].append(dict(pid=p.pid,rss=m.rss,private=m.private,read_bytes=io.read_bytes))
            result['samples'].append(sample)
    monitor_thread=threading.Thread(target=monitor,daemon=True);monitor_thread.start()
    try:
        for i in range(2):
            item={'i':i};result['requests'].append(item)
            e.streaming(dict(model='strata',messages=[dict(role='user',content=prompt)],max_tokens=2400,reasoning_effort='none',temperature=0,top_k=1,top_p=1,seed=42),item)
            code=safe_code(item['text']);path=e.ROOT/f'{label}-{i}.py';path.write_text(code)
            verify_script=e.ROOT/('verify_graph_independent.py' if task=='graph' else 'verify_cache_independent.py')
            check=subprocess.run([sys.executable,'-B',str(verify_script),str(path)],capture_output=True,text=True,timeout=30)
            item['verification']={'exit':check.returncode,'stdout':check.stdout,'stderr':check.stderr}
            item['recall']=[x in item['text'] for x in keys]
            item['occupied_context_valid']=127900<=item['usage']['prompt_tokens']<=128000 and item['usage']['total_tokens']<=131072
            item['metrics']=e.api('/metrics',timeout=5)
            receipt.write_text(json.dumps(result,indent=2))
            print(json.dumps({k:v for k,v in item.items() if k in ('i','usage','ttft_s','content_span_s','verification','recall','finish_reasons','occupied_context_valid')}),flush=True)
        result['status']='completed'
    except Exception as ex:result.update(status='failed',error=repr(ex));raise
    finally:
        stop.set();monitor_thread.join(timeout=3);receipt.write_text(json.dumps(result,indent=2))
if __name__=='__main__':main()
