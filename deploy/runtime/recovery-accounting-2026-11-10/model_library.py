"""Owned model storage; LM Studio inventory is not an inference-library source."""
import copy
from pathlib import Path, PureWindowsPath

MODEL_ROOT = Path(r'F:\Strata-data\models')
LEGACY_ROOT = PureWindowsPath(r'F:\models')


def owned_model_path(value):
    if not isinstance(value,str):
        return value
    try:
        relative=PureWindowsPath(value).relative_to(LEGACY_ROOT)
    except ValueError:
        return value
    return str(PureWindowsPath(str(MODEL_ROOT))/relative)


def owned_profile(value):
    result=copy.deepcopy(value)
    if isinstance(result.get('args'),list):
        result['args']=[owned_model_path(arg) for arg in result['args']]
    return result


def primary_model(config):
    args=config.get('args',[])
    values=[args[i+1] for i,arg in enumerate(args[:-1]) if arg in ('-m','--model','--native')]
    return values[0] if len(values)==1 and isinstance(values[0],str) else None


def profile_in_library(config,root):
    engine=config.get('engine') or 'strata'
    if not isinstance(engine,str) or engine.lower() not in ('strata','llamacpp'):
        return False
    model=primary_model(config)
    if not model:
        return False
    try:
        library=Path(root).resolve(strict=True)
        path=Path(model)
        return path.is_file() and path.resolve(strict=True).is_relative_to(library)
    except (OSError,ValueError):
        return False
