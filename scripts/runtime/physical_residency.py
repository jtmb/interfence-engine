"""Owned-process physical residency adapters; never a RAM/commit guard exemption."""
import copy
import ctypes
import math
import os

from allocation_adapters import COPIED_RESIDENCY_ADAPTER, CopiedWeights, restore_allocation_recipe

ADAPTERS = {}
MIB = 2**20


def register_physical_residency_adapter(identity, factory):
    if identity in ADAPTERS: raise ValueError('Physical residency adapter already registered: '+identity)
    ADAPTERS[identity] = factory


class WorkingSetBudget:
    """A headroom *target*, not a reservation or promise against other allocations."""
    granule = 16*MIB
    recovery_step = 128*MIB
    recovery_interval = 1.

    def __init__(self, policy):
        self.target = max(policy['physical_residency_headroom_bytes'],
                          policy['ram_stop_bytes']+policy['pressure_headroom_margin_bytes'])
        self.minimum = policy['physical_residency_minimum_working_set_bytes']
        self.margin = max(self.granule,policy['pressure_headroom_margin_bytes'])
        self.settle = policy['pressure_settle_seconds']
        self.cap = None
        self.last_change = None
        self.healthy_since = None
        self.demand_reference = 0
        self.restore_headroom = self.target+self.margin
        self.minimum_commit_recovery = policy['commit_stop_bytes']+self.margin
        self.recovery_deferred = None

    def decide(self, available, working_set, now, *, commit_headroom=None, paging_pressure=False):
        if any(type(n) not in (int,float) or not math.isfinite(n) or n<0
               for n in (available,working_set,now)):
            raise ValueError('Invalid physical-residency observation')
        if (commit_headroom is not None and (type(commit_headroom) not in (int,float) or
                not math.isfinite(commit_headroom) or commit_headroom<0)) or type(paging_pressure) is not bool:
            raise ValueError('Invalid physical-residency recovery observation')
        self.demand_reference=max(self.demand_reference,working_set)
        # RAM released by our own cap is not new capacity. A full restore must
        # be able to refill the observed footprint AND leave target/hysteresis.
        refill=max(0,self.demand_reference-working_set)
        self.restore_headroom=self.target+self.margin+refill
        healthy_commit=commit_headroom is not None and commit_headroom>=self.minimum_commit_recovery
        self.recovery_deferred=None
        if available < self.target:
            self.recovery_deferred='physical_ram_below_target'
            self.healthy_since = None
            desired = max(self.minimum,int(working_set+available-self.target)//4096*4096)
            if desired+self.granule <= working_set and (self.cap is None or desired+self.granule<=self.cap):
                return dict(operation='bound',maximum_bytes=desired)
        elif self.cap is not None:
            if not healthy_commit or paging_pressure:
                self.healthy_since=None
                self.recovery_deferred=('paging_pressure' if paging_pressure else
                    'commit_headroom_unknown' if commit_headroom is None else 'low_commit_headroom')
            elif available >= self.restore_headroom:
                if self.healthy_since is None: self.healthy_since = now
                if now-self.healthy_since >= self.settle: return dict(operation='restore')
            else:
                self.recovery_deferred='only_bounded_refill_is_affordable'
                self.healthy_since = None
                if (available>self.target+self.margin and working_set>=self.cap-self.granule and
                        now-(self.last_change if self.last_change is not None else now)>=self.recovery_interval):
                    step=min(self.recovery_step,int(available-self.target-self.margin)//4096*4096)
                    if step>=self.granule:return dict(operation='bound',maximum_bytes=self.cap+step)
        else: self.healthy_since = None
        return None

    def committed(self, action, now):
        self.cap = action.get('maximum_bytes') if action['operation']=='bound' else None
        self.last_change = now
        self.healthy_since = None


class WindowsWorkingSetAPI:
    """A retained process handle, not repeated PID lookup or global cache trimming."""
    hard_max = 0x4
    soft_min = 0x2

    def __init__(self, pid):
        if os.name!='nt': raise OSError('Windows working-set control is unavailable on this platform')
        self.kernel = ctypes.WinDLL('kernel32',use_last_error=True)
        k=self.kernel;size=ctypes.c_size_t;word=ctypes.c_ulong;handle=ctypes.c_void_p
        k.OpenProcess.argtypes=[word,ctypes.c_int,word];k.OpenProcess.restype=handle
        k.GetProcessWorkingSetSizeEx.argtypes=[handle,ctypes.POINTER(size),ctypes.POINTER(size),ctypes.POINTER(word)]
        k.SetProcessWorkingSetSizeEx.argtypes=[handle,size,size,word]
        k.CloseHandle.argtypes=[handle]
        self.handle=k.OpenProcess(0x100|0x400,False,pid)  # SET_QUOTA | QUERY_INFORMATION
        if not self.handle:raise ctypes.WinError(ctypes.get_last_error())
        try:self.original=self.read()
        except BaseException:self.close();raise

    def read(self):
        minimum=ctypes.c_size_t();maximum=ctypes.c_size_t();flags=ctypes.c_ulong()
        if not self.kernel.GetProcessWorkingSetSizeEx(self.handle,ctypes.byref(minimum),ctypes.byref(maximum),ctypes.byref(flags)):
            raise ctypes.WinError(ctypes.get_last_error())
        return dict(minimum_bytes=minimum.value,maximum_bytes=maximum.value,flags=flags.value)

    def set(self, minimum, maximum, flags):
        if not self.kernel.SetProcessWorkingSetSizeEx(self.handle,minimum,maximum,flags):
            raise ctypes.WinError(ctypes.get_last_error())
        actual=self.read()
        if (actual['minimum_bytes']!=minimum or actual['maximum_bytes']!=maximum or
                bool(actual['flags']&self.hard_max)!=bool(flags&self.hard_max)):
            raise OSError('Windows working-set control readback differs')
        return actual

    def bound(self, maximum):
        return self.set(min(self.original['minimum_bytes'],maximum),maximum,self.hard_max|self.soft_min)

    def restore(self):
        o=self.original
        return self.set(o['minimum_bytes'],o['maximum_bytes'],o['flags'])

    def close(self):
        if self.handle:
            self.kernel.CloseHandle(self.handle);self.handle=None


class StartupResidencyWindow:
    """Bounded settling before allocation, not a replacement admission floor."""
    def __init__(self,policy):
        self.target=max(policy['physical_residency_headroom_bytes'],
            policy['ram_stop_bytes']+policy['pressure_headroom_margin_bytes'])+policy['pressure_headroom_margin_bytes']
        self.commit_target=policy['commit_stop_bytes']+policy['pressure_headroom_margin_bytes']
        self.settle=policy['pressure_settle_seconds'];self.maximum_wait=policy['pressure_wait_seconds']
        self.started=None;self.healthy_since=None;self.state='checking';self.last=None

    def observe(self,sample,now):
        available=sample['available_ram'];commit=sample['commit_limit']-sample['committed']
        if any(type(n) not in (int,float) or not math.isfinite(n) or n<0 for n in (available,commit,now)):
            raise ValueError('Invalid startup residency observation')
        healthy=(available>=self.target and commit>=self.commit_target and
            not (sample['pages_input']>2048 and sample['pages_output']>256))
        self.last=dict(available_ram_bytes=available,commit_headroom_bytes=commit,sampled_at=sample['at'])
        if self.started is None:
            self.started=now
            if healthy:self.state='initially_healthy';return True
        if healthy:
            if self.healthy_since is None:self.healthy_since=now
            if now-self.healthy_since>=self.settle:self.state='settled';return True
        else:self.healthy_since=None
        if now-self.started>=self.maximum_wait:
            self.state='wait_expired_original_admission_applies';return True
        self.state='waiting';return False

    def snapshot(self):
        return dict(state=self.state,target_free_ram_bytes=self.target,maximum_wait_seconds=self.maximum_wait,
            settle_seconds=self.settle,observed=self.last,
            scope='Wait only before the owned backend starts; original RAM/commit admission and emergency checks stay authoritative.')


class OwnedWorkingSetControl:
    id = 'windows-pageable-working-set-v1'

    def __init__(self, process, policy, verify_owned, api_factory=WindowsWorkingSetAPI):
        verify_owned()
        self.verify_owned=verify_owned
        self.api=api_factory(process.pid)
        self.budget=WorkingSetBudget(policy)
        self.events=[];self.changes=0;self.last=None;self.startup=False

    @staticmethod
    def startup_window(policy):return StartupResidencyWindow(policy)

    def prepare_start(self,sample,memory,now):
        self.verify_owned()
        action=dict(operation='bound',maximum_bytes=self.budget.minimum)
        actual=self.api.bound(action['maximum_bytes'])
        self.budget.committed(action,now);self.changes+=1;self.startup=True
        self.events.append(dict(at=now,phase='before_resume',**action,verified_limits=actual))
        self.last=dict(observed_working_set_bytes=memory.get('wset',memory.get('rss')),
            available_ram_bytes=sample['available_ram'],sampled_at=sample['at'])
        return self.snapshot()

    def mark_ready(self):
        self.startup=False;self.budget.healthy_since=None

    def observe(self, sample, memory, now):
        self.verify_owned()
        working_set=memory.get('wset',memory.get('rss'))
        action=self.budget.decide(sample['available_ram'],working_set,now,
            commit_headroom=sample['commit_limit']-sample['committed'],
            paging_pressure=sample['pages_input']>2048 and sample['pages_output']>256)
        if self.startup and action and (action['operation']=='restore' or action['maximum_bytes']>self.budget.cap):
            self.budget.healthy_since=None;self.budget.recovery_deferred='native_startup_not_ready';action=None
        if action:
            self.verify_owned()
            actual=(self.api.bound(action['maximum_bytes']) if action['operation']=='bound' else self.api.restore())
            self.budget.committed(action,now);self.changes+=1
            self.events.append(dict(at=now,**action,verified_limits=actual))
            self.events=self.events[-32:]
        self.last=dict(observed_working_set_bytes=working_set,available_ram_bytes=sample['available_ram'],sampled_at=sample['at'])
        return self.snapshot()

    def snapshot(self):
        return dict(adapter=self.id,state='bounded' if self.budget.cap is not None else 'os_default',
            target_free_ram_bytes=self.budget.target,minimum_budget_bytes=self.budget.minimum,
            effective_maximum_working_set_bytes=self.budget.cap,verified_adjustments=self.changes,
            observed=self.last,recent_adjustments=copy.deepcopy(self.events),
            startup_bound_active=self.startup,
            recovery_step_bytes=self.budget.recovery_step,recovery_interval_seconds=self.budget.recovery_interval,
            demand_reference_bytes=self.budget.demand_reference,
            free_ram_required_for_full_restore_bytes=self.budget.restore_headroom,
            minimum_commit_headroom_for_recovery_bytes=self.budget.minimum_commit_recovery,
            recovery_deferred_reason=self.budget.recovery_deferred,
            scope='Only the exact Job-owned backend process; all pageable pages, not model-attributed file pages alone.',
            preserves='Virtual mappings, model bytes, GPU placement, KV contents/precision, context, threads and emergency guards.',
            tradeoff='May increase file/page faults and latency. Does not lower private commitment or reserve system RAM; external allocations can still exhaust memory.')

    def close(self):self.api.close()


class ReadyCopiedWorkingSetControl(OwnedWorkingSetControl):
    id = COPIED_RESIDENCY_ADAPTER

    def prepare_start(self, sample, memory, now):
        raise ValueError("Copied working-set control cannot set a startup cap")


def create_physical_residency(plan, policy, process, verify_owned):
    if policy is None or not policy['adaptive_residency_enabled'] or not policy['physical_residency_headroom_bytes']:
        return None
    identity=(plan.get('allocation_capabilities') or {}).get('physical_residency_adapter')
    if identity is None or identity == COPIED_RESIDENCY_ADAPTER:
        return None  # The copied adapter cannot attach through the pre-resume path.
    if 'benchmark_guard' in plan or (plan.get('allocation_policy') or {}).get('effective_mode')!='mmap':
        raise ValueError('Physical residency control requires a reviewed interactive mapped allocation')
    factory=ADAPTERS.get(identity)
    if factory is None:raise ValueError('Unsupported physical-residency adapter: '+str(identity))
    return factory(process,policy,verify_owned)


def startup_residency_window(plan,policy):
    if policy is None or not policy['adaptive_residency_enabled'] or not policy['physical_residency_headroom_bytes']:
        return None
    identity=(plan.get('allocation_capabilities') or {}).get('physical_residency_adapter')
    if identity is None or identity == COPIED_RESIDENCY_ADAPTER:
        return None
    if 'benchmark_guard' in plan or (plan.get('allocation_policy') or {}).get('effective_mode')!='mmap':
        raise ValueError('Startup residency requires a reviewed interactive mapped allocation')
    factory=ADAPTERS.get(identity)
    if factory is None:raise ValueError('Unsupported physical-residency adapter: '+str(identity))
    window=getattr(factory,'startup_window',None)
    return window(policy) if window else None


def create_ready_physical_residency(
    plan, policy, process, verify_owned, *, native_ready, resolved_load_mode
):
    """Attach the copied adapter after the guard verifies health and native allocation."""
    if (
        policy is None
        or not policy["adaptive_residency_enabled"]
        or not policy["physical_residency_headroom_bytes"]
    ):
        return None
    identity = (plan.get("allocation_capabilities") or {}).get(
        "physical_residency_adapter"
    )
    if identity != COPIED_RESIDENCY_ADAPTER or native_ready is not True:
        return None
    if resolved_load_mode != "none":
        raise ValueError(
            "Ready copied working-set control requires native confirmation of load mode none"
        )
    if (plan.get("allocation_policy") or {}).get("adapter") != CopiedWeights.id:
        raise ValueError(
            "Ready copied working-set control requires a reviewed copied allocation record"
        )
    restore_allocation_recipe(plan)
    return ReadyCopiedWorkingSetControl(process, policy, verify_owned)


register_physical_residency_adapter(OwnedWorkingSetControl.id,OwnedWorkingSetControl)
