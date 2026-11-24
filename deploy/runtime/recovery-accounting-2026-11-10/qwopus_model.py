"""Pinned dense Qwopus text profile; reuse the existing guard unchanged."""
import json
import qwen36_allocation_guard as guard

NATIVE = 'qwopus3.8-27b-coder-flash-q4km-mtp-llamacpp'
ALIAS = 'qwopus-coder-flash'
LIVE_QUANTS = ('q4km','iq4xs')  # Latest user floor; retain Q3 metadata as history only.


def build_plan(gpu_layers=44, mtp=3, ubatch=256, threads=12, cpu_ffn=0, repack=False, cache='q8_0', kv_gpu=True, ffn_mode='all', batch_threads=None, backend_sampling=False, draft_p_min=0., quant='q4km', draft_sampling='probabilistic', cpu_affinity='none', no_op_offload=False, cache_v=None):
    if quant not in guard.QWOPUS_QUANTS:raise guard.GuardError('Unreviewed Qwopus artifact')
    if quant not in LIVE_QUANTS:raise guard.GuardError('Hey_Dummy! Qwopus weight floor is IQ4_XS; Q3 trials are historical')
    if draft_sampling not in ('greedy','probabilistic'):raise guard.GuardError('Unreviewed draft sampler')
    model_path,model_bytes,model_hash,receipt,header_path,quant_name=guard.QWOPUS_QUANTS[quant]
    native=NATIVE if quant=='q4km' else NATIVE.replace('q4km',quant)
    # b11988 counts n_layer_all + the output layer when placing tensors.
    # This GGUF has64 target +1 NextN blocks:66 includes layer0 as well.
    if gpu_layers not in range(32, 67) or mtp not in (1,2,3,4,6,8) or ubatch not in (64,128,256) or threads not in (6,8,12):
        raise guard.GuardError('Unreviewed Qwopus placement/batch')
    if cache not in ('q8_0','q5_0','q5_1'):
        raise guard.GuardError('Unreviewed Qwopus KV precision')
    cache_v=cache if cache_v is None else cache_v
    if cache_v not in ('q8_0','q5_0','q5_1'):
        raise guard.GuardError('Unreviewed Qwopus V precision')
    if draft_p_min not in (0.,.5,.75,.9):raise guard.GuardError('Unreviewed MTP confidence cutoff')
    batch_threads=threads if batch_threads is None else batch_threads
    if batch_threads not in (6,8,12):raise guard.GuardError('Unreviewed prompt thread count')
    if ffn_mode not in ('all','gate-up'):raise guard.GuardError('Unreviewed FFN tensor group')
    if cpu_ffn and (gpu_layers not in (65,66) or cpu_ffn not in (6,7,8,9,10,11,12,16,20,24,28,32,36,40)):
        raise guard.GuardError('Explicit FFN offload requires the all-layer GPU layout')
    header = json.loads((guard.ROOT/header_path).read_text())
    meta = header['metadata']; tensors = {x['name'] for x in header['tensors']}
    required = {'blk.64.nextn.eh_proj.weight','blk.64.nextn.enorm.weight','blk.64.nextn.hnorm.weight',
                'blk.64.nextn.shared_head_norm.weight','blk.64.attn_q.weight','blk.64.ffn_down.weight'}
    if (meta.get('general.architecture') != 'qwen35' or meta.get('qwen35.block_count') != 65 or
        meta.get('qwen35.nextn_predict_layers') != 1 or not required.issubset(tensors)):
        raise guard.GuardError('Actual integrated Qwopus MTP header differs')
    args = ['-m',model_path,'--ctx-size','131072','--parallel','1','--device','Vulkan0',
        '--n-gpu-layers',str(gpu_layers),'--flash-attn','on','--cache-type-k',cache,'--cache-type-v',cache_v,
        '--batch-size','512','--ubatch-size',str(ubatch),'--threads',str(threads),'--threads-batch',str(batch_threads),
        '--jinja','--fit','off','--no-context-shift','--no-repack','--load-mode','none','--no-host',
        '--cache-ram','0','--ctx-checkpoints','0','--log-verbosity','4',
        '--spec-type','draft-mtp','--spec-draft-n-max',str(mtp),'--spec-draft-n-min','0',
        '--spec-draft-p-min',format(draft_p_min,'g'),'--spec-draft-ngl','99','--spec-draft-device','Vulkan0',
        '--spec-draft-type-k',cache,'--spec-draft-type-v',cache_v,'--spec-draft-n-ubatch','32',
        '--spec-draft-sampling',draft_sampling,'--override-tensor',r'^output\.weight$=Vulkan0']
    if cpu_ffn:
        ids='|'.join(str(i) for i in range(cpu_ffn))
        group='gate|up' if ffn_mode=='gate-up' else 'gate|up|down'
        args[-1] += ',' + r'^blk\.(' + ids + r')\.ffn_('+group+r')\.weight$=CPU'
    if repack:args.remove('--no-repack')
    if not kv_gpu:args.append('--no-kv-offload')
    if backend_sampling:args.append('--backend-sampling')
    if no_op_offload:args.append('--no-op-offload')
    if cpu_affinity not in ('none','ccd0','ccd1'):
        raise guard.GuardError('Unreviewed CPU thread placement')
    if cpu_affinity!='none':
        # GetLogicalProcessorInformationEx witness in the declared task root:
        # L3 domains0xFFF/0xFFF000, two adjacent logical CPUs per physical core.
        if threads!=6 or batch_threads not in (6,12):
            raise guard.GuardError('CCD placement requires6 decode and6/12 batch threads')
        mask='0x555' if cpu_affinity=='ccd0' else '0x555000'
        args+=['--cpu-mask',mask,'--cpu-strict','1',
               '--cpu-mask-batch',mask if batch_threads==6 else '0x555555','--cpu-strict-batch','1']
    return {'exe':guard.EXE,'argv':args+['--host','127.0.0.1','--port',str(guard.PORT),'--alias',native],
        'model_id':native,'quant_key':quant,
        'model':{'path':model_path,'bytes':model_bytes,'sha256':model_hash,
                 'quantization':quant_name,'integrated_mtp':True,'identity':meta['general.name']},
        'verified_head':{'path':model_path,'bytes':model_bytes,'sha256':model_hash,'integrated':True},
        'mtp_requirement':'Actual integrated block64 NextN tensors; require native draft/acceptance counts',
        'context_capacity':131072,'text_only':True,'gpu_layers':gpu_layers,'cpu_ffn_layers':cpu_ffn,'cpu_ffn_mode':ffn_mode,
        'target_kv':cache,'draft_kv':cache,'target_kv_v':cache_v,'draft_kv_v':cache_v,'kv_gpu':kv_gpu,
        'draft_max':mtp,'draft_p_min':draft_p_min,'draft_sampling':draft_sampling,'threads':threads,'batch_threads':batch_threads,'cpu_affinity':cpu_affinity,'no_op_offload':no_op_offload,'ubatch':ubatch,'cpu_repack':repack,'backend_sampling':backend_sampling,'load_mode_requested':'none (ordinary CPU buffers)',
        'startup_timeout_seconds':guard.STARTUP_TIMEOUT,'hard_ram_floor_bytes':4*guard.GIB,
        'hard_commit_floor_bytes':4*guard.GIB,'early_stop_bytes':5*guard.GIB,
        'allocations':{'cpu_model':None,'vulkan_model':None,'staging':None,'kv':None,'compute':None},
        'allocation_variable':'Pinned '+quant_name+' weights; GPU/FFN placement and explicitly user-selected '+cache+' KV',
        'cache_tradeoff':'No host prompt cache/checkpoints; lower RAM and less prompt reuse. Selected target/draft K '+cache+' / V '+cache_v+'; original weights and context retained'}
