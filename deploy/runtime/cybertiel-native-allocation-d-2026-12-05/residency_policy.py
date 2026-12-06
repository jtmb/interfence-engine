"""Interactive feedback, not a benchmark exemption or a live heap-resize claim."""
import copy


class ResidencyFeedback:
    def __init__(self, baseline, policy):
        self.policy = dict(policy)
        self.initial_shared = self.reference = baseline['gpu_shared']
        self.plateau = self.plateau_at = self.spill_at = self.paging_at = None
        self.recovering_at = None
        self.previous_state = 'monitoring'
        self.events = []
        self.learned = 0
        self.current = None
        self.gpu_target = policy['dedicated_vram_reserve_bytes']
        self.gpu_plateau = self.gpu_plateau_at = self.gpu_plateau_low = None
        self.gpu_adjustments = 0

    def observe(self, sample, now):
        p = self.policy
        free = sample['gpu_total'] - sample['gpu_dedicated']
        commit = sample['commit_limit'] - sample['committed']
        margin = p['pressure_headroom_margin_bytes']
        signals = []
        if sample['available_ram'] < p['ram_stop_bytes'] + margin:
            signals.append('low_ram_headroom')
        if commit < p['commit_stop_bytes'] + margin:
            signals.append('low_commit_headroom')
        # Machine-wide hard faults alone are not proof that the model is swapping.
        paging = p['paging_guard_enabled'] and sample['pages_input'] > 2048 and sample['pages_output'] > 256
        self.paging_at = (now if self.paging_at is None else self.paging_at) if paging else None
        if self.paging_at is not None and now - self.paging_at >= 2:
            signals.append('sustained_system_paging')
        settle = p['pressure_settle_seconds']
        minimum_gpu = min(p['dedicated_vram_reserve_bytes'],p['pressure_gpu_minimum_headroom_bytes'])
        gpu_tolerance = max(8*2**20,min(64*2**20,margin))
        if free < minimum_gpu:
            signals.append('low_dedicated_gpu_headroom')
            self.gpu_plateau = self.gpu_plateau_at = self.gpu_plateau_low = None
        elif free < self.gpu_target:
            # The saved GPU reserve is a load-admission/performance target, not
            # proof that an already-loaded backend cannot execute. Learn stable
            # live headroom only above the explicit minimum and with healthy
            # RAM/commit/paging; do not starve a model forever for a small miss.
            if signals:
                self.gpu_plateau = self.gpu_plateau_at = self.gpu_plateau_low = None
            else:
                if self.gpu_plateau is None or abs(free-self.gpu_plateau)>gpu_tolerance:
                    self.gpu_plateau = self.gpu_plateau_low = free
                    self.gpu_plateau_at = now
                self.gpu_plateau_low = min(self.gpu_plateau_low,free)
                if now-self.gpu_plateau_at >= settle:
                    self.gpu_target = max(minimum_gpu,self.gpu_plateau_low-margin)
                    self.gpu_adjustments += 1
                    self.events.append(dict(at=now,action='adapted_live_gpu_request_target',
                        target_bytes=self.gpu_target,observed_free_bytes=free,admission_reserve_unchanged=True))
                    self.gpu_plateau = self.gpu_plateau_at = self.gpu_plateau_low = None
                else: signals.append('low_dedicated_gpu_headroom')
        else:
            self.gpu_plateau = self.gpu_plateau_at = self.gpu_plateau_low = None
            if self.gpu_target<p['dedicated_vram_reserve_bytes'] and free>=p['dedicated_vram_reserve_bytes']+margin:
                self.gpu_target = p['dedicated_vram_reserve_bytes']
                self.events.append(dict(at=now,action='restored_live_gpu_request_target',target_bytes=self.gpu_target))
        delta = max(0, sample['gpu_shared'] - self.reference)
        spill = p['shared_gpu_growth_enabled'] and delta > p['shared_gpu_sustained_growth_bytes']
        self.spill_at = (now if self.spill_at is None else self.spill_at) if spill else None
        shared = p['shared_gpu_growth_enabled'] and (delta > p['shared_gpu_hard_growth_bytes'] or
            (self.spill_at is not None and now - self.spill_at >= p['shared_gpu_sustained_seconds']))
        state = 'monitoring'
        if signals:
            state = 'waiting_for_headroom'
            self.recovering_at = self.plateau = self.plateau_at = None
        elif shared:
            # Learn a measured plateau only while real memory headroom is healthy.
            # This adapter-wide counter cannot attribute growth to our model.
            if self.plateau is None or abs(sample['gpu_shared'] - self.plateau) > 8*2**20:
                self.plateau, self.plateau_at = sample['gpu_shared'], now
            if now - self.plateau_at >= settle:
                self.reference = sample['gpu_shared']
                self.learned += 1
                self.plateau = self.plateau_at = self.spill_at = None
                self.events.append(dict(at=now, action='learned_healthy_shared_plateau', reference_bytes=self.reference))
            else:
                signals.append('settling_adapter_shared_memory')
                state = 'settling_shared_memory'
            self.recovering_at = None
        else:
            self.plateau = self.plateau_at = None
            if self.previous_state in ('waiting_for_headroom', 'recovering_headroom'):
                if self.recovering_at is None: self.recovering_at = now
                if now - self.recovering_at < settle: state = 'recovering_headroom'
                else: self.recovering_at = None
        if state != self.previous_state:
            self.events.append(dict(at=now, action=state, signals=list(signals)))
        self.events = self.events[-32:]
        self.previous_state = state
        self.current = dict(state=state, accepting_requests=state=='monitoring', signals=signals,
            sampled_at=sample['at'], scope='adapter-wide telemetry; not model-attributed allocation',
            message=('Model stays loaded; new requests wait for measured headroom/settling.' if state!='monitoring'
                     else 'Model remains resident; measured headroom permits requests.'),
            free_ram_bytes=sample['available_ram'], commit_headroom_bytes=commit, free_dedicated_gpu_bytes=free,
            initial_shared_reference_bytes=self.initial_shared, shared_reference_bytes=self.reference,
            shared_growth_bytes=delta, learned_shared_references=self.learned,
            configured_gpu_admission_reserve_bytes=p['dedicated_vram_reserve_bytes'],
            effective_gpu_request_headroom_bytes=self.gpu_target,
            minimum_gpu_request_headroom_bytes=minimum_gpu,gpu_target_adjustments=self.gpu_adjustments,
            gpu_plateau_tolerance_bytes=gpu_tolerance,
            settle_seconds=settle, plateau_tolerance_bytes=8*2**20,
            request_wait_seconds=p['pressure_wait_seconds'], recent_transitions=copy.deepcopy(self.events),
            capabilities=dict(request_backpressure=True, measured_shared_reference=True,adaptive_gpu_request_target=True,
                live_gpu_layer_resize=False, live_context_resize=False),
            unchanged='Weights, context, KV precision, placement, threads, sampling and active requests are not modified.')
        return copy.deepcopy(self.current)
