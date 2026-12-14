"""Reviewed allocation transformations, independent of model identity/inventory."""
import copy
from dataclasses import dataclass
import hashlib
import json

ADAPTERS = {}
COPIED_RESIDENCY_ADAPTER = 'windows-pageable-working-set-ready-only-v1'


def register_allocation_adapter(adapter):
    if adapter.id in ADAPTERS: raise ValueError('Allocation adapter already registered: '+adapter.id)
    ADAPTERS[adapter.id] = adapter


def argv_hash(argv):
    return hashlib.sha256(json.dumps(argv,separators=(',',':')).encode()).hexdigest()


@dataclass(frozen=True)
class FileBackedWeights:
    id: str = 'llamacpp-file-backed-v1'
    flag: str = '--load-mode'
    source: str = 'none'
    target: str = 'mmap'

    def prepare(self, plan):
        result = copy.deepcopy(plan); args = result['argv']
        if args.count(self.flag)!=1 or args.index(self.flag)+1>=len(args):
            raise ValueError('File-backed loading requires one explicit allocation flag')
        index = args.index(self.flag)+1
        if args[index]!=self.source:
            raise ValueError('Saved allocation mode differs from the reviewed adapter source')
        if 'allocation_policy' in plan: raise ValueError('Allocation recipe is already transformed')
        result['allocation_policy'] = dict(adapter=self.id,version=1,
            original_mode=self.source,effective_mode=self.target,
            original_argv_sha256=argv_hash(args),original_description=plan.get('load_mode_requested'),
            description_present='load_mode_requested' in plan,
            explanation='Read-only file-backed CPU weights; the OS adjusts page residency without private copies or mlock.',
            preserves='Same model bytes, precision, context, caches, GPU/CPU placement, threads, MTP and sampling.',
            tradeoff='File faults/I/O can increase if active weight pages exceed available physical RAM; no TPS claim.')
        args[index] = self.target
        result['load_mode_requested'] = self.target+' (interactive file-backed weights; OS-managed residency, no mlock)'
        return result

    def restore(self, plan):
        result = copy.deepcopy(plan); record = result.pop('allocation_policy')
        args = result['argv']
        if args.count(self.flag)!=1 or args.index(self.flag)+1>=len(args) or args[args.index(self.flag)+1]!=self.target:
            raise ValueError('Effective file-backed allocation flag differs')
        args[args.index(self.flag)+1] = self.source
        if record.get('description_present'): result['load_mode_requested'] = record.get('original_description')
        else: result.pop('load_mode_requested',None)
        if argv_hash(args)!=record.get('original_argv_sha256') or self.prepare(result)!=plan:
            raise ValueError('Allocation change differs from the exact reviewed transformation')
        return result


class CopiedWeights:
    """Record the reviewed private-copy recipe without changing any arguments."""

    id = "llamacpp-copied-weights-v1"
    interactive_default = "copied"

    def prepare(self, plan):
        if "benchmark_guard" in plan or "allocation_policy" in plan:
            raise ValueError(
                "Copied working-set control requires an untransformed interactive recipe"
            )
        capabilities = plan["allocation_capabilities"]
        if (
            capabilities.get("adapter") != self.id
            or capabilities.get("interactive_default") != self.interactive_default
            or capabilities.get("physical_residency_adapter")
            != COPIED_RESIDENCY_ADAPTER
        ):
            raise ValueError("Missing reviewed copied allocation capabilities")
        args = plan["argv"]
        load_flags = [
            arg for arg in args if arg.split("=", 1)[0] in ("--load-mode", "-lm")
        ]
        if load_flags != ["--load-mode"] or args[args.index("--load-mode") + 1 :][
            :1
        ] != ["none"]:
            raise ValueError(
                "Copied working-set control requires exactly one explicit --load-mode none"
            )

        result = copy.deepcopy(plan)
        result["allocation_policy"] = dict(
            adapter=self.id,
            version=1,
            original_mode="none",
            effective_mode="none",
            original_argv_sha256=argv_hash(args),
            explanation="Keep the saved private-copy allocation; working-set control is eligible only after native readiness.",
        )
        return result

    def restore(self, plan):
        original = copy.deepcopy(plan)
        del original["allocation_policy"]
        if self.prepare(original) != plan:
            raise ValueError(
                "Allocation record differs from the exact reviewed copied recipe"
            )
        return original


class DirectIOMappedHostWeights:
    """Direct I/O for device weights, read-only file mapping for host weights (llama.cpp patch
    llamacpp-b13171-dio-map-host), with the CUDA backend's mapped-memory pinning disabled.

    The arguments are unchanged; only a reviewed process environment is added, so the OS (and the
    owned physical-residency control) can reclaim host weight pages instead of holding a private copy.
    """

    id = "llamacpp-dio-mapped-host-v1"
    interactive_default = "file-backed"
    environment = {"LLAMA_DIO_MAP_HOST": "1", "GGML_CUDA_REGISTER_HOST": "0"}

    def prepare(self, plan):
        if "benchmark_guard" in plan or "allocation_policy" in plan or "environment_overrides" in plan:
            raise ValueError("Mapped host weights require an untransformed interactive recipe")
        args = plan["argv"]
        load_flags = [arg for arg in args if arg.split("=", 1)[0] in ("--load-mode", "-lm")]
        if load_flags != ["--load-mode"] or args[args.index("--load-mode") + 1:][:1] != ["dio"]:
            raise ValueError("Mapped host weights require exactly one explicit --load-mode dio")
        result = copy.deepcopy(plan)
        result["allocation_policy"] = dict(
            adapter=self.id, version=1, original_mode="dio", effective_mode="mmap",
            original_argv_sha256=argv_hash(args),
            explanation="Device weights load with direct I/O; host weights are read-only file mappings "
                        "that the OS and the owned working-set control can reclaim; no pinning, no private copy.",
            preserves="Same model bytes, precision, context, caches, GPU/CPU placement, threads and sampling.",
            tradeoff="When RAM is short, host weight pages are re-read from the model file and decode slows.")
        result["environment_overrides"] = dict(self.environment)
        return result

    def restore(self, plan):
        original = copy.deepcopy(plan)
        del original["allocation_policy"]
        del original["environment_overrides"]
        if self.prepare(original) != plan:
            raise ValueError("Allocation record differs from the exact reviewed mapped-host recipe")
        return original


def prepare_interactive_allocation(plan):
    capabilities = plan.get('allocation_capabilities')
    if capabilities is None: return copy.deepcopy(plan)  # Unreviewed backends retain their saved allocation.
    if not isinstance(capabilities,dict) or capabilities.get('interactive_default') not in ('file-backed','copied'):
        raise ValueError('Unsupported allocation capability declaration')
    adapter = ADAPTERS.get(capabilities.get('adapter'))
    if adapter is None: raise ValueError('No reviewed allocation adapter: '+str(capabilities.get('adapter')))
    if capabilities['interactive_default'] != getattr(adapter,'interactive_default','file-backed'):
        raise ValueError('Allocation capability does not match the reviewed adapter')
    return adapter.prepare(plan)


def restore_allocation_recipe(plan):
    record = plan.get('allocation_policy') or {}
    capabilities = plan.get('allocation_capabilities') or {}
    adapter = ADAPTERS.get(record.get('adapter'))
    if adapter is None or capabilities.get('adapter')!=record.get('adapter'):
        raise ValueError('Unreviewed effective allocation adapter')
    return adapter.restore(plan)


register_allocation_adapter(FileBackedWeights())
register_allocation_adapter(CopiedWeights())
register_allocation_adapter(DirectIOMappedHostWeights())
