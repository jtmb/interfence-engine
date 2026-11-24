"""Opt-in verified-model lifecycle using the same allocation guard as benchmarks.

Existing Strata, LM Studio and interactive 9B profiles never enter this path.
The explicit pinned 9B comparison clones use a bounded benchmark-only policy.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import threading
import time

import qwen36_allocation_guard as guard
from model_library import owned_profile


RESOURCE_STOPS = frozenset({'physical RAM admission/early-stop limit',
    'commit headroom admission/early-stop limit', 'dedicated GPU headroom early-stop limit',
    'shared GPU growth hard limit', 'sustained shared GPU growth',
    'sustained hard-fault/write pressure', 'Stale/future telemetry'})


def retryable_retired_stop(report, identity, *, interactive=False):
    """Evidence gate, not a retry loop. Hardware/unknown/native errors stay blocked."""
    samples = report.get('samples') or []
    errors = report.get('telemetry_errors') or []
    reason = report.get('reason')
    if (not isinstance(samples, list) or not isinstance(errors, list) or not isinstance(reason, str) or
            any(not isinstance(sample, dict) or not isinstance(sample.get('new_errors'), list) for sample in samples)):
        return False
    events = [event for sample in samples for event in sample.get('new_errors', [])]
    return bool(identity and report.get('ownership') == identity and
        report.get('status') == 'stopped' and report.get('retired') is True and
        report.get('action_worker_retired', True) is True and
        report.get('telemetry_worker_retired') is True and not report.get('retirement_error') and
        not (report.get('allocations') or {}).get('native_errors') and
        not (report.get('log_observation') or {}).get('backlog_bytes') and
        all(sample.get('events_ok') is True for sample in samples) and
        (not events or (interactive and all(guard.nonfatal_interactive_event(event) for event in events))) and
        (not errors or (reason == 'Stale/future telemetry' and
                        all(error == reason for error in errors))) and
        (reason in RESOURCE_STOPS or (reason == 'new WHEA/display/System error' and events)))


def stop_description(report):
    if report.get('status') in ('bounded_inference_completed', 'ready_no_inference') and not report.get('reason'):
        return None
    reason = report.get('reason') or 'The previous load did not finish'
    if reason == 'new WHEA/display/System error':
        events = (report.get('abort_sample') or {}).get('new_errors') or []
        summaries = {event.get('record'): event for sample in report.get('samples', [])
                     for event in sample.get('new_errors', []) if isinstance(event, dict)}
        events = [{**event, **summaries.get(event.get('record'), {})}
                  for event in events if isinstance(event, dict)]
        details = [f"{event.get('provider', 'Unknown provider')} event {event.get('id', '?')}"
                   + (f" ({event['service']})" if event.get('service') else '')
                   for event in events[:4] if isinstance(event, dict)]
        if details: reason = 'Windows System error: '+', '.join(details)
    return reason


def benchmark_guard_options(seconds):
    """Only a bounded, explicit benchmark may opt into this stricter policy."""
    if type(seconds) is not int or not 60 <= seconds <= 3600:
        raise guard.GuardError('CyberTiel benchmark duration must be 60..3600 integer seconds')
    return {'action_timeout': seconds, 'extra_startup_reserve': True,
            'require_dedicated_vram_reserve': True, 'limit_shared_gpu_growth': True}


def runtime_plan(config, model, port):
    config=owned_profile(config)
    if 'placement_fit' in config:
        # Outermost declaration: the load-time fit is applied in _start from fresh
        # telemetry; the saved recipe beneath it is resolved and verified unchanged.
        from expert_placement import capabilities
        original=dict(config);declared=original.pop('placement_fit')
        plan=runtime_plan(original,model,port)
        plan['placement_capabilities']=dict(declared)
        try:capabilities(plan)
        except ValueError as error:raise guard.GuardError(str(error)) from error
        return plan
    if 'native_allocation' in config:
        if 'native_workspace' in config:raise guard.GuardError('Native allocation adapters cannot be nested')
        from native_allocation_runtime import prepare_plan
        original=dict(config);descriptor=original.pop('native_allocation')
        return prepare_plan(runtime_plan(original,original['model_name'],port),descriptor,model)
    if 'native_workspace' in config:
        from native_workspace_runtime import prepare_plan
        original = dict(config)
        descriptor = original.pop('native_workspace')
        # The private diagnostic selector is an alias only; original model/recipe
        # authority is still checked recursively by its existing backend adapter.
        return prepare_plan(runtime_plan(original,original['model_name'],port),descriptor,model)
    if config.get('qwen_guard') in ('agentic9b-q8-screen-v1','ornith9b-conservative-v1'):
        from agentic9b_runtime import runtime_plan as agentic9b_plan
        return agentic9b_plan(config,model,port)
    if config.get('qwen_guard')=='cybertiel-conservative-v1':
        from cybertiel_model import runtime_plan as cybertiel_runtime_plan
        return cybertiel_runtime_plan(config,model,port)
    if config.get('qwen_guard')=='bonsai-conservative-v1':
        from bonsai_model import runtime_plan as bonsai_runtime_plan
        return bonsai_runtime_plan(config,model,port)
    if config.get('qwen_guard') != 'conservative-v1' or port != 19082:
        raise guard.GuardError('Unreviewed guarded runtime profile/binding')
    if config['exe'] != guard.EXE or config['exe_sha256'] != 'da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036':
        raise guard.GuardError('Unreviewed guarded executable')
    args = list(config['args'])
    path = args[args.index('-m')+1] if args.count('-m')==1 else None
    qwopus = any(path==v[0] for v in guard.QWOPUS_QUANTS.values())
    cache = args[args.index('--cache-type-k')+1] if args.count('--cache-type-k')==1 else None
    if not qwopus or cache not in ('q8_0','q5_0','q5_1'):cache='q8_0'
    cache_v=args[args.index('--cache-type-v')+1] if qwopus and args.count('--cache-type-v')==1 else cache
    if cache_v not in ('q8_0','q5_0','q5_1'):raise guard.GuardError('Unreviewed runtime V precision')
    required = {'--ctx-size': '131072', '--parallel': '1', '--device': 'Vulkan0',
                '--cache-type-k': cache, '--cache-type-v': cache_v,
                '--flash-attn': 'on', '--load-mode': 'none', '--spec-type': 'draft-mtp'}
    for k,v in required.items():
        if args.count(k) != 1 or args[args.index(k)+1] != v:
            raise guard.GuardError('Protected runtime setting differs: '+k)
    for k in ('--host','--port','--alias','--mlock','--mmap') + (() if qwopus else ('--no-kv-offload',)):
        if any(x == k or x.startswith(k+'=') for x in args):
            raise guard.GuardError('Conflicting runtime binding/allocation option')
    if '--no-host' not in args or args.count('-m') != 1:
        raise guard.GuardError('Reviewed non-pinned allocation mode required')
    path = args[args.index('-m')+1]
    weights = 'qwopus' if qwopus else 'unsloth' if path == guard.UNSLOTH_MODEL else 'hauhaucs' if path == guard.MODEL else None
    if not weights: raise guard.GuardError('Unreviewed Qwen artifact')
    if weights == 'qwopus':
        from qwopus_model import build_plan
        placement=config.get('qwopus_placement')
        if not isinstance(placement,dict) or placement.get('cache')!=cache:
            raise guard.GuardError('Selected Qwopus placement descriptor unavailable')
        plan = build_plan(**placement)
        expected=list(plan['argv'])
        for flag in ('--host','--port','--alias'):
            i=expected.index(flag);del expected[i:i+2]
        if args!=expected:raise guard.GuardError('Qwopus launch differs from the selected benchmark profile')
        for flag in ('--spec-draft-type-k','--spec-draft-type-v'):
            if args.count(flag)!=1 or args[args.index(flag)+1]!=(cache_v if flag.endswith('-v') else cache):
                raise guard.GuardError('Protected Qwopus draft KV precision differs')
    else: plan = guard.load_plan(weights)
    if weights == 'hauhaucs' and (args.count('--spec-draft-model') != 1 or args[args.index('--spec-draft-model')+1] != guard.HEAD):
        raise guard.GuardError('Verified external head required')
    if weights in ('unsloth','qwopus') and '--spec-draft-model' in args:
        raise guard.GuardError('Integrated MTP must not duplicate external weights')
    plan.update(argv=args+['--host','127.0.0.1','--port',str(port),'--alias',model],
                port=port, purpose='managed interactive lifecycle, not a performance benchmark',
                load_mode_requested='none (ordinary CPU buffers)',
                profile_args_sha256=hashlib.sha256(json.dumps(args).encode()).hexdigest())
    return plan


class GuardedQwen:
    def __init__(self, config, model, port, parent_owner, key, *, benchmark_seconds=None,
                 benchmark_no_op_offload=False, benchmark_cpu_gate_up23=False,
                 benchmark_cpu24_v2_vision_min1024=False,
                 benchmark_cpu24_min1024_rebar=False, interactive_settings=None):
        benchmark = None
        if type(benchmark_no_op_offload) is not bool or (benchmark_no_op_offload and benchmark_seconds is None):
            raise guard.GuardError('No-op-offload requires explicit bounded CyberTiel benchmark mode')
        if type(benchmark_cpu_gate_up23) is not bool or (benchmark_cpu_gate_up23 and
                (benchmark_seconds is None or not benchmark_no_op_offload)):
            raise guard.GuardError('CPUgate/up23 native trial requires bounded no-op-offload benchmark mode')
        if (type(benchmark_cpu24_v2_vision_min1024) is not bool or
                (benchmark_cpu24_v2_vision_min1024 and
                 (benchmark_seconds is None or benchmark_no_op_offload or benchmark_cpu_gate_up23))):
            raise guard.GuardError('CPU24/min1024 trial requires its own bounded CyberTiel benchmark mode')
        if (type(benchmark_cpu24_min1024_rebar) is not bool or
                (benchmark_cpu24_min1024_rebar and
                 (benchmark_seconds is None or benchmark_no_op_offload or benchmark_cpu_gate_up23 or
                  benchmark_cpu24_v2_vision_min1024))):
            raise guard.GuardError('CPU24/min1024/ReBAR trial requires its own bounded CyberTiel benchmark mode')
        if benchmark_seconds is not None:
            benchmark = benchmark_guard_options(benchmark_seconds)
            if config.get('qwen_guard') != 'cybertiel-conservative-v1':
                raise guard.GuardError('Benchmark guard mode is restricted to CyberTiel')
        self.plan = runtime_plan(config, model, port)
        screen9b=self.plan.get('artifact_kind')=='agentic9b-q8-screen-v1'
        ornith9b=self.plan.get('artifact_kind')=='ornith9b-conservative-v1'
        if screen9b:
            benchmark={'action_timeout':600,'extra_startup_reserve':True,
                'require_dedicated_vram_reserve':True,'limit_shared_gpu_growth':True}
        if benchmark_cpu24_min1024_rebar:
            from cybertiel_model import NATIVE, cpu24_min1024_rebar_benchmark_plan
            if model != NATIVE or '--mmproj' not in self.plan['argv']:
                raise guard.GuardError('CPU24/min1024/ReBAR trial requires the pinned CyberTiel vision model')
            candidate = cpu24_min1024_rebar_benchmark_plan(config)
            candidate_args = list(candidate['argv'])
            candidate_args[candidate_args.index('--port') + 1] = str(port)
            self.plan.update(candidate, argv=candidate_args, port=port, text_only=False)
        elif benchmark_cpu24_v2_vision_min1024:
            from cybertiel_model import NATIVE, gate_up24_noop_benchmark_plan
            if model != NATIVE or '--mmproj' not in self.plan['argv']:
                raise guard.GuardError('CPU24/min1024 trial requires the pinned CyberTiel vision model')
            candidate = gate_up24_noop_benchmark_plan(config)
            candidate_args = list(candidate['argv'])
            candidate_args[candidate_args.index('--port') + 1] = str(port)
            host_index = candidate_args.index('--host')
            candidate_args[host_index:host_index] = ['--image-min-tokens', '1024']
            self.plan.update(argv=candidate_args, port=port, text_only=False,
                benchmark_cpu_gate_up_layers=24, benchmark_op_offload=False,
                benchmark_label='cpu24-v2-vision-min1024-baseguard-v2',
                purpose='Bounded native CyberTiel gameplay validation using the qualified CPU24/no-op/min1024 candidate',
                placement_source=candidate['placement_source'])
        elif benchmark_cpu_gate_up23:
            from cybertiel_model import gate_up23_benchmark_plan
            candidate = gate_up23_benchmark_plan(config)
            index = self.plan['argv'].index('--override-tensor') + 1
            self.plan['argv'][index] = candidate['argv'][candidate['argv'].index('--override-tensor') + 1]
            self.plan['benchmark_cpu_gate_up_layers'] = 23
        if benchmark_no_op_offload:
            self.plan['argv'].insert(self.plan['argv'].index('--host'), '--no-op-offload')
        if benchmark is None:
            from allocation_adapters import prepare_interactive_allocation
            self.plan = prepare_interactive_allocation(self.plan)
        self.parent_owner = parent_owner
        self.environment = os.environ.copy()
        self.environment['LLAMA_API_KEY'] = key
        if screen9b or ornith9b:
            from agentic9b_runtime import environment_for_plan
            self.environment=environment_for_plan(self.plan,self.environment)
        if self.plan.get('artifact_kind') == 'cybertiel-mtp-q4xl-v1':
            overrides = self.plan.get('environment_overrides', {})
            if self.plan.get('native_workspace_adapter'):
                from native_workspace_runtime import MODE_ENV
                overrides = {k:v for k,v in overrides.items() if k!=MODE_ENV}
            from cybertiel_model import DISABLE_HOST_VISIBLE, environment_for_plan
            inherited_vk = {k: v for k, v in os.environ.items()
                            if k.startswith(('GGML_VK_', 'GGML_VULKAN_'))}
            if benchmark_cpu24_min1024_rebar or self.plan.get('managed_profile_id'):
                expected_overrides=({} if benchmark_cpu24_min1024_rebar else
                    {'CYBERTIEL_STREAM_EXPERT_RELEASE':'1'})
                if (any(k != DISABLE_HOST_VISIBLE or v != '1' for k, v in inherited_vk.items()) or
                        overrides != expected_overrides or self.plan.get('environment_remove') != [DISABLE_HOST_VISIBLE]):
                    raise guard.GuardError('Unreviewed ReBAR process environment')
                self.environment = environment_for_plan(self.plan, self.environment)
                if DISABLE_HOST_VISIBLE in self.environment:
                    raise guard.GuardError('ReBAR disable variable remains in the owned process environment')
            else:
                if overrides != {'GGML_VK_DISABLE_HOST_VISIBLE_VIDMEM':'1'}:
                    raise guard.GuardError('Unreviewed CyberTiel Vulkan memory placement')
                self.environment.update(overrides)
        if self.plan.get('native_workspace_adapter'):
            from native_workspace_runtime import MODE_ENV
            descriptor = self.plan['native_workspace_adapter']['descriptor']
            self.environment[MODE_ENV] = descriptor['mode']
        self.process = None
        self.report = None
        self.ready = threading.Event()
        self.release = threading.Event()
        self.done = threading.Event()
        self.thread = None
        self.output = None
        # Keep stopped Qwen3.6 admissions protected. Separately authorized Qwopus
        # uses its own durable latch; the shared Job and port serialize all engines.
        self.family=('agentic9b' if screen9b else 'ornith9b' if ornith9b else 'cybertiel' if self.plan.get('artifact_kind')=='cybertiel-mtp-q4xl-v1' else
            'bonsai2' if self.plan.get('artifact_kind')=='bonsai2-nonmtp-v1' else
            'qwopus' if any(self.plan['model']['path']==v[0] for v in guard.QWOPUS_QUANTS.values()) else 'qwen')
        self.guard_options = benchmark or {
            'action_timeout': None, 'extra_startup_reserve': False,
            'require_dedicated_vram_reserve': self.family != 'cybertiel',
            'limit_shared_gpu_growth': self.family != 'cybertiel'}
        if self.plan.get('managed_profile_id') and benchmark is None:
            # Carry the winning screen's memory policy into interactive use.
            # A session lifetime is not an inference benchmark deadline.
            self.guard_options={'action_timeout':None,'extra_startup_reserve':True,
                'require_dedicated_vram_reserve':True,'limit_shared_gpu_growth':True}
        if benchmark is None:
            # Explicit owner change for managed interactive use, not a benchmark
            # relaxation. Both sampler and foreground checks receive this value.
            from interactive_guard_settings import defaults, resolve
            values = defaults() if interactive_settings is None else interactive_settings['values']
            policy = resolve(values, self.guard_options['require_dedicated_vram_reserve'],
                             self.guard_options['limit_shared_gpu_growth'])
            self.guard_options['interactive_policy'] = policy
            floor, commit_floor = policy['ram_stop_bytes'], policy['commit_stop_bytes']
            self.plan.update(hard_ram_floor_bytes=floor, early_stop_bytes=floor,
                hard_commit_floor_bytes=commit_floor, commit_early_stop_bytes=commit_floor,
                physical_ram_policy='interactive-configurable-v1', commit_policy='interactive-configurable-v1',
                effective_interactive_policy=dict(policy),
                guard_settings_revision=interactive_settings['revision'] if interactive_settings is not None else 'defaults')
            if self.plan.get('native_allocation_adapter'):
                from native_allocation_runtime import environment_for_plan
                self.environment,self.plan['native_allocation_admission']=environment_for_plan(self.plan,policy,self.environment)
        elif interactive_settings is not None:
            raise guard.GuardError('Interactive settings cannot override a benchmark')
        if benchmark is not None:
            purpose = ('Bounded native 9B agentic quality screen; original interactive profiles unchanged' if screen9b else
                       'Bounded native CyberTiel Doom gameplay validation; no interactive policy change'
                       if benchmark_cpu24_v2_vision_min1024 else
                       'Bounded CyberTiel ReBAR memory-placement benchmark; no interactive policy change'
                       if benchmark_cpu24_min1024_rebar else
                       'Bounded native CyberTiel benchmark; no interactive policy change')
            self.plan.update(purpose=purpose,
                text_only='--mmproj' not in self.plan['argv'],
                 benchmark_guard={'mode': 'agentic9b-screen-v1' if screen9b else 'cybertiel-benchmark-v1',
                    'startup_admission_bytes': 8*guard.GIB,
                    'dedicated_vram_reserve_bytes': guard.GIB, **benchmark})
            if benchmark_no_op_offload:
                self.plan['benchmark_guard']['no_op_offload'] = True
            if benchmark_cpu_gate_up23:
                self.plan['benchmark_guard']['cpu_gate_up_layers'] = 23
            if benchmark_cpu24_v2_vision_min1024:
                self.plan['benchmark_guard'].update(candidate_id='cpu24-v2-vision-min1024-baseguard-v2',
                    cpu_gate_up_layers=24, no_op_offload=True, image_min_tokens=1024)
            if benchmark_cpu24_min1024_rebar:
                self.plan['benchmark_guard'].update(candidate_id='cpu24-v2-vision-min1024-rebar-visible-memory-v1',
                    cpu_gate_up_layers=24, no_op_offload=True, image_min_tokens=1024,
                    rebar_visible_memory=True)
        self.output_root=guard.ROOT
        if screen9b or ornith9b:
            from agentic9b_models import WORK
            self.output_root=WORK/'runtime'
        self.marker = self.output_root/(self.family+'-managed-admission.json')
        self.marker_bytes = None
        self.start_error = None
        self.previous_stop = None
        self.load_progress = dict(phase='pending', label='Waiting to load', fraction=None, source='controller')
        self.load_started_at = None
        self.load_finished_at = None
        self.residency = None
        self.residency_lock = threading.Lock()

    def set_residency(self, value):
        with self.residency_lock:
            self.residency = json.loads(json.dumps(value)) if value is not None else None

    def wait_for_capacity(self):
        """Bounded backpressure before a request; never cancel a stream or unload."""
        policy = self.plan.get('effective_interactive_policy') or {}
        if not policy.get('adaptive_residency_enabled'): return
        deadline = time.monotonic() + policy['pressure_wait_seconds']
        while True:
            with self.residency_lock: feedback = self.residency
            if self.done.is_set():
                raise guard.GuardError(self.rejection_message())
            if feedback is not None and time.monotonic()-feedback['sampled_at'] <= guard.MAX_AGE and feedback['accepting_requests']:
                return
            if time.monotonic() >= deadline:
                from model_controller import Busy
                raise Busy('Model kept loaded: new request deferred by memory-pressure feedback; retry after headroom recovers')
            self.done.wait(.1)

    def set_load_progress(self, value):
        self.load_progress = dict(value)
        if value.get('phase') == 'ready':
            self.load_finished_at = time.monotonic()

    def owner_factory(self):
        session = self

        class Owner(guard.DiagnosticOwnership):
            def __init__(self):
                super().__init__('Local\\HeyDummyQwenManaged19082')

            def attach(self, process):
                session.process = process
                # Attach suspended to both controller lifetime and private retirement jobs.
                session.parent_owner.attach(process)
                super().attach(process)
                record = guard.identity(process,session.plan['exe'],session.plan['argv'])
                admitted = {'state':'admitted','model':session.plan['argv'][-1],
                            'process':record,'output':str(session.output),
                            'consumer':'Fail closed after an interrupted or failed managed Qwen load; normal verified unload retires this marker'}
                raw = (json.dumps(admitted,indent=2)+'\n').encode()
                with session.marker.open('xb') as f:
                    f.write(raw);f.flush();os.fsync(f.fileno())
                session.marker_bytes = raw

        return Owner()

    def live_action(self):
        self.ready.set()
        while not self.release.wait(.1):
            if self.process is not None and self.process.poll() is not None:
                raise guard.GuardError('Owned model exited outside an unload')
        return {'unload_requested': True}

    def work(self):
        try:
            self.report = guard.run_guard(self.plan, self.output, owner_factory=self.owner_factory,
                ready_action=self.live_action, sample_limit=4096,
                environment=self.environment, progress_callback=self.set_load_progress,
                residency_callback=self.set_residency, **self.guard_options)
        except BaseException as error:
            self.report = {'status':'stopped', 'reason':str(error), 'retired':False}
        finally:
            if self.marker_bytes is not None:
                try:
                    if self.marker.read_bytes() != self.marker_bytes:
                        raise guard.GuardError('Managed admission marker changed; preserved')
                    if self.report.get('status') == 'bounded_inference_completed' and self.report.get('retired') and not self.report.get('retirement_error'):
                        self.marker.unlink()
                        self.report['managed_admission_retired'] = True
                    elif self.verified_resource_retirement():
                        # Preserve the failure witness without permanently fencing
                        # later explicit user requests. Known freshness stops may
                        # be retried after exact retirement and clean observed
                        # events. Unknown/hardware stops stay fenced.
                        destination = self.output/'admission-retired.json'
                        self.marker.rename(destination)
                        self.report['managed_admission_retired'] = True
                        self.report['retired_admission_record'] = str(destination)
                    else:
                        stopped = json.loads(self.marker_bytes)
                        stopped.update(state='stopped_requires_review',reason=self.report.get('reason'),
                                       retired=self.report.get('retired'),report=str(self.output/'result.json'))
                        with self.marker.open('wb') as f:
                            f.write((json.dumps(stopped,indent=2)+'\n').encode());f.flush();os.fsync(f.fileno())
                    (self.output/'result.json').write_text(json.dumps(self.report,indent=2)+'\n')
                except BaseException as error:
                    self.report['retirement_error'] = str(error)
            self.environment = None
            if self.report.get('status') == 'stopped':
                self.set_load_progress(dict(phase='failed', label=self.report.get('reason') or 'Model load stopped',
                                            fraction=None, source='guard'))
            else:
                self.set_load_progress(dict(phase='unloaded', label='Model unloaded', fraction=None, source='guard'))
            if self.load_finished_at is None:
                self.load_finished_at = time.monotonic()
            self.done.set()

    def verified_resource_retirement(self):
        report = self.report or {}
        if (self.process is None or self.process.poll() is None or
                (report.get('reason') == 'Stale/future telemetry' and not report.get('samples'))):
            return False
        original = json.loads(self.marker_bytes or b'{}')
        return retryable_retired_stop(report, original.get('process'),
                                      interactive='interactive_policy' in self.guard_options)

    def recover_previous_admission(self):
        """A later Load request may recover proven benign retirement, never spawn/replay."""
        failure = 'The previous load has not confirmed safe retirement'
        try:
            if self.marker.is_symlink() or self.marker.stat().st_size > 65536:
                raise ValueError('The previous load record cannot be verified')
            marker_raw = self.marker.read_bytes(); marker = json.loads(marker_raw)
            failure = marker.get('reason') or failure
            if (self.family != 'cybertiel' or 'benchmark_guard' in self.plan or
                    marker.get('state') != 'stopped_requires_review' or
                    marker.get('model') != self.plan['argv'][-1]):
                raise ValueError('The previous load has not confirmed a recoverable stop')
            output = Path(marker['output']); report_path = Path(marker['report'])
            root = self.output_root.resolve()
            if (output.is_symlink() or report_path.is_symlink() or
                    output.resolve().parent != root or report_path.resolve() != output.resolve()/'result.json' or
                    report_path.stat().st_size > 16*1024*1024):
                raise ValueError('The previous load report cannot be verified')
            report_raw = report_path.read_bytes(); report = json.loads(report_raw)
            self.previous_stop = {**report, 'report':str(report_path)}
            failure = stop_description(report)
            if marker.get('reason') != report.get('reason') or marker.get('retired') is not True:
                raise ValueError('The previous load has not confirmed safe retirement')
            # Older summaries omitted the service name. Read exact matching records,
            # never modify original evidence or assume all service failures are benign.
            reviewed = json.loads(report_raw); observed = []; reader = None
            for sample in reviewed.get('samples') or []:
                for event in sample.get('new_errors', []):
                    if (event.get('provider') == 'Service Control Manager' and event.get('id') == 7023 and
                            event.get('level') == 2 and type(event.get('record')) is int and
                            event['record'] > 0 and not event.get('service')):
                        if reader is None: reader = guard.WindowsEvents()
                        rows = reader.query(f"*[System[EventRecordID={event['record']}]]", limit=1)
                        if len(rows) != 1 or any(rows[0].get(key) != event.get(key)
                                                for key in ('record','provider','id','level')):
                            raise ValueError('The original Windows event could not be verified')
                        event.update(rows[0]); observed.append(rows[0])
            self.previous_stop = {**reviewed, 'report':str(report_path)}
            failure = stop_description(reviewed)
            if not retryable_retired_stop(reviewed, marker.get('process'), interactive=True):
                raise ValueError('Retry is blocked by unconfirmed retirement or an unresolved hardware/unknown error')
            identity = marker['process']
            try:
                process = guard.psutil.Process(identity['pid'])
                if process.create_time() == identity['created']:
                    raise ValueError('The previous model process is still running')
            except guard.psutil.NoSuchProcess:
                pass
            guard.preflight_host(controller_pid=os.getpid())
            destination = output/'admission-retired-on-retry.json'
            receipt = output/'admission-retry-review.json'
            if destination.exists() or receipt.exists():
                raise ValueError('A previous recovery record already exists; existing evidence was preserved')
            if self.marker.read_bytes() != marker_raw or report_path.read_bytes() != report_raw:
                raise ValueError('The previous load evidence changed during verification')
            record = {'reason':failure, 'marker_sha256':hashlib.sha256(marker_raw).hexdigest(),
                      'report_sha256':hashlib.sha256(report_raw).hexdigest(), 'observed_events':observed,
                      'retirement_verified':True, 'automatic_load_replay':False}
            with receipt.open('x') as stream: stream.write(json.dumps(record,indent=2)+'\n')
            self.marker.rename(destination)
            if destination.read_bytes() != marker_raw or report_path.read_bytes() != report_raw:
                raise ValueError('Recovery preservation verification failed')
        except (OSError, ValueError, KeyError, RuntimeError, guard.psutil.Error) as error:
            raise guard.GuardError(f'Previous model stopped: {failure}. {error}. No replacement model was started.') from error

    def start(self):
        self.load_started_at = time.monotonic()
        self.set_load_progress(dict(phase='preflight', label='Checking model, engine and GPU identity', fraction=None, source='controller'))
        try: return self._start()
        except BaseException as error:
            self.start_error = str(error)
            self.set_load_progress(dict(phase='failed', label=str(error), fraction=None, source='guard'))
            self.load_finished_at = time.monotonic()
            raise

    def _start(self):
        if self.marker.exists():
            self.recover_previous_admission()
        self.fit_expert_placement()
        guard.preflight(self.plan, controller_pid=os.getpid())
        stamp = datetime.datetime.now().astimezone().strftime('%Y-%m-%d_%H%M%S_%f')
        mode = 'benchmark' if 'benchmark_guard' in self.plan else 'managed'
        self.output = self.output_root/(stamp+'_'+mode+'-'+self.family+'-'+self.plan['model']['quantization'])
        self.output.mkdir(exist_ok=False)
        (self.output/'plan.json').write_text(json.dumps(self.plan,indent=2)+'\n')
        self.thread = threading.Thread(target=self.work,daemon=True)
        self.thread.start()
        from physical_residency import startup_residency_window
        window=startup_residency_window(self.plan,self.guard_options.get('interactive_policy'))
        startup_wait=window.maximum_wait if window is not None else 0
        deadline = time.monotonic()+guard.STARTUP_TIMEOUT+startup_wait+5
        while not self.ready.is_set() and not self.done.wait(.05):
            if time.monotonic() >= deadline:
                self.close()
                raise guard.GuardError('Guarded startup did not confirm readiness')
        if self.done.is_set() or not self.ready.is_set():
            self.close()
            raise guard.GuardError((self.report or {}).get('reason','Guarded startup failed'))

    def fit_expert_placement(self, telemetry_factory=None):
        """Declared profiles only: fit CPU expert prefix to fresh GPU headroom at load."""
        if not self.plan.get('placement_capabilities') or 'benchmark_guard' in self.plan or 'placement_policy' in self.plan:
            return
        from expert_placement import fit_plan
        policy = self.guard_options.get('interactive_policy') or {}
        reserve = policy.get('dedicated_vram_reserve_bytes')
        reserve = guard.GIB if reserve is None else reserve
        self.set_load_progress(dict(phase='preflight', label='Fitting expert placement to free GPU memory', fraction=None, source='controller'))
        telemetry = (telemetry_factory or guard.NativeTelemetry)()
        try: sample = telemetry.sample()
        finally: telemetry.close()
        try: self.plan = fit_plan(self.plan, sample, reserve, policy.get('physical_residency_headroom_bytes', 2*guard.GIB))
        except (ValueError, KeyError, OSError) as error:
            raise guard.GuardError('Expert placement fit refused: '+str(error)) from error

    def close(self):
        self.release.set()
        if self.thread and not self.done.wait(45):
            raise guard.GuardError('Guard retirement has not completed; no replacement allowed')
        if self.thread: self.thread.join(timeout=1)
        if self.process is not None and (not self.report or not self.report.get('retired')
                or self.report.get('retirement_error') or self.process.poll() is None):
            raise guard.GuardError('Exact guarded process retirement unconfirmed')

    def snapshot(self):
        clean_unload = (self.done.is_set() and (self.report or {}).get('status') == 'bounded_inference_completed'
                        and (self.report or {}).get('retired') is True and not self.report.get('retirement_error'))
        value = {'kind':{'agentic9b':'agentic9b-q8-screen-v1','ornith9b':'ornith9b-conservative-v1','cybertiel':'cybertiel-conservative-v1','qwopus':'qwopus-conservative-v1','bonsai2':'bonsai2-conservative-v1','qwen':'qwen36-conservative-v1'}[self.family], 'state':'unloaded' if clean_unload else 'stopped' if self.done.is_set() or self.start_error else 'ready' if self.ready.is_set() else 'starting',
                'hard_ram_floor_bytes':self.plan.get('hard_ram_floor_bytes',4*guard.GIB),
                'hard_commit_floor_bytes':self.plan.get('hard_commit_floor_bytes',4*guard.GIB),
                'early_stop_bytes':self.plan.get('early_stop_bytes',5*guard.GIB), 'startup_timeout_seconds':guard.STARTUP_TIMEOUT,
                'commit_early_stop_bytes':self.plan.get('commit_early_stop_bytes',5*guard.GIB),
                'startup_commit_admission_bytes':self.plan.get('effective_interactive_policy',{}).get('commit_admission_bytes',
                    (8 if self.guard_options['extra_startup_reserve'] else 5)*guard.GIB),
                'reason':stop_description(self.report) if self.report else self.start_error,
                'retired':(self.report or self.previous_stop or {}).get('retired'),
                 'report':str(self.output/'result.json') if self.output else (self.previous_stop or {}).get('report')}
        value['model'] = self.plan['argv'][-1]
        if self.plan.get('allocation_policy'):
            value['allocation_policy'] = dict(self.plan['allocation_policy'])
        elif not self.plan.get('allocation_capabilities'):
            value['allocation_policy'] = {'effective_mode':'saved profile',
                'explanation':'No reviewed automatic allocation adapter for this runtime; saved settings remain authoritative.'}
        if self.plan.get('native_allocation_admission'):
            value['native_allocation_admission']=dict(self.plan['native_allocation_admission'])
            value['native_runtime_adapter']=self.plan['native_allocation_adapter']['descriptor']['adapter']
        elapsed = (max(0., (self.load_finished_at or time.monotonic())-self.load_started_at)
                   if self.load_started_at is not None else 0.)
        value['load_progress'] = {**self.load_progress, 'elapsed_seconds': elapsed}
        if 'benchmark_guard' in self.plan:
            value['benchmark_guard'] = dict(self.plan['benchmark_guard'])
        if self.plan.get('managed_profile_id'):
            value.update(managed_profile_id=self.plan['managed_profile_id'],
                startup_admission_bytes=self.plan.get('effective_interactive_policy',{}).get('ram_admission_bytes',8*guard.GIB),
                dedicated_vram_reserve_bytes=guard.GIB,
                shared_gpu_growth_guard=True)
        if 'effective_interactive_policy' in self.plan:
            policy = dict(self.plan['effective_interactive_policy'])
            value.update(effective_interactive_policy=policy, guard_settings_revision=self.plan['guard_settings_revision'],
                dedicated_vram_reserve_bytes=policy['dedicated_vram_reserve_bytes'],
                shared_gpu_growth_guard=policy['shared_gpu_growth_enabled'])
        if (self.report or {}).get('violation'):
            value['violation'] = dict(self.report['violation'])
        with self.residency_lock:
            if self.residency is not None:
                feedback = json.loads(json.dumps(self.residency))
                if value['state'] in ('stopped','unloaded'):
                    feedback.update(last_observed_state=feedback['state'], accepting_requests=False,
                        state='emergency_stopped' if value['state']=='stopped' else 'unloaded',
                        message=('Model is not resident: '+(value['reason'] or 'guarded load stopped')
                                 if value['state']=='stopped' else 'Model was unloaded; feedback is historical.'))
                value['residency'] = feedback
        return value

    def rejection_message(self):
        snapshot = self.snapshot()
        reason = snapshot.get('reason') or 'Guarded startup failed'
        violation = snapshot.get('violation')
        if violation:
            reason += ('; '+violation['setting']+': observed '+format(violation['observed_bytes']/1_000_000,'.2f')+
                       ' MB, configured '+format(violation['limit_bytes']/1_000_000,'.2f')+' MB')
        if self.previous_stop or (self.start_error and self.marker.exists()):
            return reason
        return reason+'. Open Memory guards in the app to inspect interactive limits.'
