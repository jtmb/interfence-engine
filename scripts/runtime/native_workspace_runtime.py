"""Explicit side-by-side native workspace adapters; no implicit engine promotion."""
import copy
import hashlib
import json
from pathlib import Path

from allocation_adapters import argv_hash

MODE_ENV = 'STRATA_VK_WORKSPACE_MODE'
ADAPTER = 'vulkan-workspace-v1'
OWNED_STAGE_ROOT = Path(r'D:\Codex\strata\model-console')


def verified_bundle(descriptor, original_exe):
    if set(descriptor) != {'adapter','manifest','manifest_sha256','mode'}:
        raise ValueError('Native workspace descriptor fields differ')
    if descriptor['adapter'] != ADAPTER or descriptor['mode'] not in ('measure','adaptive'):
        raise ValueError('Unsupported native workspace adapter/mode')
    manifest = Path(descriptor['manifest'])
    raw = manifest.read_bytes()
    if hashlib.sha256(raw).hexdigest() != descriptor['manifest_sha256']:
        raise ValueError('Native workspace build manifest changed')
    data = json.loads(raw)
    if data.get('state') != 'built_not_model_qualified' or data.get('native_policy_cpu_tests') is not True:
        raise ValueError('Native workspace build lacks its CPU gate')
    runtime = Path(data['runtime_directory'])
    owner_root = Path(data['output_owner_root']).resolve()
    if not owner_root.is_relative_to(OWNED_STAGE_ROOT.resolve()) or not runtime.resolve().is_relative_to(owner_root):
        raise ValueError('Native runtime is outside its declared owned stage')
    baseline = Path(original_exe).parent
    names = set()
    changed = set()
    for item in data['files']:
        name = item['name']
        if Path(name).name != name or name in names:
            raise ValueError('Invalid/duplicate native bundle member')
        names.add(name)
        candidate = runtime/name
        if candidate.stat().st_size != item['bytes'] or hashlib.sha256(candidate.read_bytes()).hexdigest() != item['sha256']:
            raise ValueError('Native workspace bundle changed: '+name)
        if name == 'native-workspace-probe.exe': continue
        original = baseline/name
        if not original.is_file(): raise ValueError('Unexpected native bundle dependency: '+name)
        if hashlib.sha256(original.read_bytes()).hexdigest() != item['sha256']: changed.add(name)
    if changed != {'ggml-vulkan.dll'} or Path(original_exe).name not in names:
        raise ValueError('Workspace adapter may replace only its Vulkan backend')
    if {p.name for p in runtime.iterdir() if p.is_file()} != names:
        raise ValueError('Unreviewed extra native runtime files')
    return runtime/Path(original_exe).name


def prepare_plan(plan, descriptor, requested_alias):
    if 'benchmark_guard' in plan or 'native_workspace_adapter' in plan:
        raise ValueError('Native workspace diagnostics cannot replace a benchmark/nested adapter')
    args = plan['argv']
    if args.count('--alias') != 1 or args.index('--alias')+1 >= len(args):
        raise ValueError('One explicit original native alias required')
    if MODE_ENV in plan.get('environment_overrides', {}):
        raise ValueError('Native workspace environment already set')
    executable = verified_bundle(descriptor, plan['exe'])
    result = copy.deepcopy(plan)
    index = args.index('--alias')+1
    marker = dict(descriptor=copy.deepcopy(descriptor), original_exe=plan['exe'],
                  original_alias=args[index], original_argv_sha256=argv_hash(args), effective_alias=requested_alias)
    result['exe'] = str(executable)
    result['argv'][index] = requested_alias
    result.setdefault('environment_overrides', {})[MODE_ENV] = descriptor['mode']
    result['native_workspace_adapter'] = marker
    return result


def restore_plan(plan):
    """Validate the exact native-only transformation before original recipe checks."""
    result = copy.deepcopy(plan)
    marker = result.pop('native_workspace_adapter')
    if set(marker) != {'descriptor','original_exe','original_alias','original_argv_sha256','effective_alias'}:
        raise ValueError('Native workspace transformation metadata differs')
    if 'benchmark_guard' in result: raise ValueError('Native workspace cannot override benchmark admission')
    expected = verified_bundle(marker['descriptor'], marker['original_exe'])
    if result['exe'] != str(expected): raise ValueError('Native workspace executable differs')
    args = result['argv']
    if args.count('--alias') != 1 or args[args.index('--alias')+1] != marker['effective_alias']:
        raise ValueError('Native workspace effective alias differs')
    args[args.index('--alias')+1] = marker['original_alias']
    if argv_hash(args) != marker['original_argv_sha256']:
        raise ValueError('Native workspace changed protected recipe arguments')
    result['exe'] = marker['original_exe']
    if result['environment_overrides'].pop(MODE_ENV) != marker['descriptor']['mode']:
        raise ValueError('Native workspace mode differs')
    return result
