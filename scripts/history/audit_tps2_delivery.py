"""Read retained qualification and current runtime state before closing the TPS goal."""
import datetime,hashlib,json,pathlib,subprocess,urllib.request
import psutil
ROOT=pathlib.Path(r'F:\Lean-AMD');E=ROOT/'evidence';S=ROOT/'strata'
def read(name):return json.loads((E/name).read_text('utf-8-sig'))
def sha(path):return hashlib.sha256(pathlib.Path(path).read_bytes()).hexdigest()
def need(condition,message):
    if not condition:raise RuntimeError(message)
out=E/'strata-tps2-completion-audit.json'
need(not out.exists(),'Preserve existing completion audit')
comparison=read('strata-tps2-installed-async-balanced-vs-control.json')
installed=read('strata-tps2-installed-async-balanced.json')
cfgpath=S/'strata-coder-uncensored-latest.json';cfg=json.loads(cfgpath.read_text('utf-8-sig'))
need(sha(cfgpath).upper()=='5CBD76ECD33369CDC89B04FCA2E8EB8830224F297BE1648BC33F6CD1778F14DB','Qualified profile changed')
need(sha(S/'recovery/strata-coder-uncensored.pre-tps2.json').upper()=='267C2331E05579751949E89907D33BEBD25901E4D2EA77FB936676267883EDCB','Recovery source changed')
need(comparison['verified_requests_each']==6 and comparison['candidate_faster_positions']==6 and comparison['paired_geometric_rate_ratio']>1.05,'Installed gain not confirmed')
need(installed['model_unloaded'] and not installed['children_after_unload'],'Installed performance model not retired')
def scalar(flag):return cfg['args'][cfg['args'].index(flag)+1]
need(all(scalar(k)==v for k,v in {'--max-context':'131072','--kv':'int8','--vram-reserve-mib':'0','--resident-budget-gib':'3.5','--adapt-async':'1','--expert-cache':'4100','--prefill':'auto','--spec':'4'}.items()),'Protected settings changed')
need(all(cfg['env'][k]=='0' for k in ['STRATA_ROUTE_PRIOR','STRATA_ROUTE_TAIL_SKIP','STRATA_RESIDENT_PIN','STRATA_SH_STREAM','STRATA_UNBUFFERED_LOAD']),'Unqualified environment enabled')
need(comparison['memory_gib']['candidate']['private']<=comparison['memory_gib']['control']['private'],'Matched private commit regressed')
quality=read('strata-tps2-async-balanced-native-review.json')
need(all(quality[k] for k in ['independentPassed','manualDiffApproved','reopenPassed','matchedCacheNonRegression','frozenRepairVerified']),'Broad coding workflow incomplete')
graph=read('strata-tps2-async-balanced-graph.json');g=graph['requests'][0]
need(graph['server_stopped'] and not graph['children_after_unload'] and g['verification']['exit']==0 and g['ordered_retrieval_correct'] and g['occupied_context_valid'] and 'stop' in g['finish_reasons'],'Graph correctness/context/retirement failed')
native=read('strata-opencode-tps2-installed-async-auth.json')
need(native['installedAuthenticatedEndpoint'] and native['cliExit']==0 and native['tests_after']['exit']==0 and native['changedFiles']==['cache.py'] and native['untrackedFiles']==[] and native['testProtected'] and native['readmeProtected'] and native['serverStopped'],'Installed native task gate failed')
project=pathlib.Path(native['project'])
need(sha(project/'test_cache.py')==native['initialHashes']['test_cache.py'] and sha(project/'README.md')==native['initialHashes']['README.md'],'Protected native inputs changed')
diff=subprocess.check_output(['git','-C',str(project),'diff','--','cache.py'],text=True,encoding='utf-8',stderr=subprocess.PIPE)
need(diff==native['diff'],'Native source changed after reviewed independent verification')
reopen=read('strata-opencode-tps2-installed-async-auth-reopen.json')
need(reopen['passed'] and reopen['reopenServerExited'] and reopen['databaseIntegrity']=='ok','Native session reopening failed')
cancel=read('strata-tps2-installed-async-auth-cancel-retry-review.json')
need(cancel['passed'] and sha(cancel['originalReceipt']).upper()==cancel['originalSHA256'] and sha(cancel['protocolSource']).upper()==cancel['protocolSourceSHA256'],'Cancellation protocol/evidence review changed')
life=read('strata-tps2-async-installed-lifecycle.json')
need(life['status']=='passed' and life['restartNewPID'] and life['restartAnswerCorrect'] and not life['healthAfterUnload']['loaded'] and not life['engineChildrenAfterUnload'] and not life['modelProcessesAfterStop'],'Existing batch restart/unload failed')
need(not any(p.info['name'].lower() in ('strata.exe','opencode.exe') for p in psutil.process_iter(['name'])),'Model/native process remains')
with urllib.request.urlopen(f'http://{cfg["host"]}:{cfg["port"]}/health',timeout=5) as response:health=json.load(response)
need(health['service']=='strata' and health['api_key'] and not health['loaded'] and health['max_context']==131072 and health['model']==cfg['model_name'],'Installed service final state failed')
identity=read('strata-preserved-model-identity.json')
need(sha(r'C:\Users\james\Strata\strata-coder-uncensored.json').upper()==identity['originalProfileSHA256'],'Legacy source profile changed')
need(sha(r'F:\Strata-data\control-vectors\Huihui-Qwen3.8-Flash-Next-refusal-direction-r.gguf').upper()==identity['vectorSHA256'],'Huihui vector changed')
need(sha(r'F:\Strata-data\packs\coder-iq1_m\native_experts.txt')==identity['packProvenance']['native_experts_sha256'],'Native layout changed')
for shard in identity['packProvenance']['shards']:
    need((pathlib.Path(r'F:\Strata-data\models\coder-IQ1_M')/shard['name']).stat().st_size==shard['size'],'Original GGUF size changed')
need(sha(cfg['exe'])==comparison['engineSHA256'],'Engine digest changed')
need(not list(S.glob('*pending.json')),'Pending source replacement remains')
cleanup=[];cleanup_index=[]
for path in sorted(E.glob('strata-tps2-*cleanup.json')):
    data=json.loads(path.read_text('utf-8-sig'))
    cleanup_index.append(dict(receipt=path.name,sha256=sha(path),removed_entries=len(data.get('removed',[])),removed_file_bytes=sum(r.get('bytes',0) for r in data.get('removed',[]))))
    for removed in data.get('removed',[]):cleanup.append(dict(receipt=path.name,**removed))
need(sum(x.get('bytes',0) for x in cleanup)==34301640,'Binding cleanup inventory does not reconcile')
protected={r['path']:r.get('reason','Earlier exact target preservation rule') for name in ['strata-tps2-cleanup-retained.json','strata-tps2-restoration-unproven-temp.json'] for r in read(name)['paths']}
protected[str(S/'state/tmp/comgr-24020-2-475605')]='Original safety-refused exact tree; no alternate deletion'
protected[str(S/'state/tmp/opencode')]='Earlier unexpected-ownership safety retention in strata-output-reconciliation.json'
for r in read('strata-tps2-final-empty-cleanup.json')['retained']:protected[r['path']]=r['reason']
remaining=[]
for path,reason in protected.items():
    target=pathlib.Path(path)
    if target.exists():remaining.append(dict(path=path,file_bytes=sum(p.stat().st_size for p in target.rglob('*') if p.is_file()),reason=reason))
need(all(x['file_bytes']==0 for x in remaining),'Protected scratch unexpectedly contains files')
need(all(str(p) in protected for p in (S/'state/tmp').iterdir()),'Unreconciled temporary path remains')
need(not list((S/'state/tmp').glob('.bun-*')),'Reproducible native bindings remain')
record=dict(utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),status='verified-delivery',owner='01a18130-9906-7300-bbbb-c95240186afe',profileSHA256=sha(cfgpath),requirements={
 'repeated_correct_near128k_improvement':dict(receipt='strata-tps2-installed-async-balanced-vs-control.json',sha256=sha(E/'strata-tps2-installed-async-balanced-vs-control.json'),requests_each=6,faster_positions=6,pooled_tps=comparison['pooled_tps'],paired_geometric_rate_ratio=comparison['paired_geometric_rate_ratio']),
 'frozen_model_and_context':dict(verified=True,gguf_sizes_match=True,full_gguf_hash_not_repeated=True,basis='Existing exact paths/layout/vector and read-only use of protected model files; no requantization or new model'),
 'memory_and_latency':dict(installed_private_gib=comparison['memory_gib'],fresh_ttft_s=comparison['fresh_ttft_s'],broader_cache_working_set_gib=dict(control=23.012001037597656,candidate=23.456546783447266),note='Buffered file working set varies by workload; private commit stayed16.4GiB. Graph automatic planner selected2560/ring48 under current host cache, so its146.35sTTFT is unpaired, not a latency improvement claim'),
 'coding_quality':dict(intervals='12of12 independent candidate outputs pass across isolated/installed six-request runs',graph=g['verification'],cache_first_answers=quality['firstAnswerCounts'],frozen_cache_correction=quality['repairVerification'],native_public_tests=8,native_independent_observed_operations=18000,native_codeSHA256=sha(project/'cache.py'),native_manual_diff='Only expired-key purge scans every key then deletes expired entries; other source and protected inputs unchanged'),
 'native_session_reopen':reopen,'authenticated_cancellation_retry':dict(passed=True,receipt='strata-tps2-installed-async-auth-cancel-retry-review.json',original_label_failure_preserved=True),
 'existing_launcher_restart_unload':dict(passed=True,receipt='strata-tps2-async-installed-lifecycle.json'),
 'final_service':health,
 'cleanup':dict(removed_file_bytes=sum(x.get('bytes',0) for x in cleanup),receipt_index=cleanup_index,retained_empty_exceptions=remaining,required_runtime=str(S/'candidate-0.1.52'),required_runtime_consumer='Existing installed Strata launcher/HTTP service; retain until replacement or retirement',unique_history=str(S/'opencode/data'),required_runtime_state=str(S/'state'),minimal_source_and_evidence='Keep source, configs, unique generated programs, logs, receipts and recovery bytes; no new build/dependency copies',linux_filesystem_recovery_bytes=0),
 'recovery':dict(path=str(S/'restore-pre-tps2-profile.ps1'),source=str(S/'recovery/strata-coder-uncensored.pre-tps2.json'),sourceSHA256='267c2331e05579751949e89907d33bebd25901e4d2ea77fb936676267883edcb',validation='Source hash and PowerShell syntax checked; prior exact profile restoration is recorded in strata-tps2-default-restored.json. New convenience command has not been invoked to undo this qualified profile.')})
out.write_text(json.dumps(record,indent=2))
print(json.dumps(dict(status=record['status'],profileSHA256=record['profileSHA256'],removedFileBytes=record['requirements']['cleanup']['removed_file_bytes'],retainedEmptyExceptions=len(remaining),audit=str(out))))
