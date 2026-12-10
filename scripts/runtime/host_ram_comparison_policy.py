"""Independent strict and saved guards for a Host-RAM comparison position."""

from qwen36_allocation_guard import GuardError, Policy


class HostRamComparisonPolicy:
    """One pair of independent policies for one comparison position."""

    def __init__(self, baseline, now, *, saved_policy):
        # Use the saved profile's effective values. The benchmark defaults must
        # not decide what an interactive setting of Auto means for that profile.
        if not isinstance(saved_policy, dict) or any(
            saved_policy.get(key) is None
            for key in ("dedicated_vram_reserve_bytes", "shared_gpu_growth_enabled")
        ):
            raise GuardError("Comparison requires the resolved saved guard settings")

        baseline = dict(baseline)
        self._strict = Policy(
            baseline,
            now,
            physical_ram_floor_gib=5,
            require_dedicated_vram_reserve=True,
            limit_shared_gpu_growth=True,
        )
        self._saved = Policy(baseline, now, interactive_policy=saved_policy)
        self.violation = None

    @property
    def residency(self):
        return self._saved.residency

    def check(self, sample, now, *, admission=False, mapped_file_reads=False):
        """Return blocking reasons by policy; an empty dict means both passed.

        Invalid telemetry raises as in Policy. On valid telemetry both guards
        see every sample, even when one blocks, so their timers stay independent.
        """
        failures = {}
        self.violation = None
        for name, policy in (("strict", self._strict), ("saved", self._saved)):
            reason = policy.check(
                sample,
                now,
                admission=admission,
                mapped_file_reads=mapped_file_reads,
            )
            if reason is not None:
                failures[name] = reason
                if policy.violation and self.violation is None:
                    self.violation = dict(policy.violation, policy=name)
        return failures
