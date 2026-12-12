"""Owned model storage; LM Studio inventory is not an inference-library source."""
import copy
import os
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


def profile_in_library(config,root,extra_roots=()):
    """True when the profile's primary model is a file inside an owned library root.

    ``extra_roots`` are additional owned roots the catalog declares explicitly
    (``model_library_extra_roots``), e.g. an SSD for models whose weights are paged
    from the file; LM Studio's inventory is never one of them.
    """
    engine=config.get('engine') or 'strata'
    if not isinstance(engine,str) or engine.lower() not in ('strata','llamacpp'):
        return False
    model=primary_model(config)
    if not model:
        return False
    roots=[root,*(extra_roots or ())]
    try:
        path=Path(model)
        if not path.is_file():
            return False
        resolved=path.resolve(strict=True)
    except (OSError,ValueError):
        return False
    for candidate in roots:
        if isinstance(candidate,os.PathLike):
            candidate=os.fspath(candidate)
        if not isinstance(candidate,str) or not candidate:
            continue
        if PureWindowsPath(candidate)==LEGACY_ROOT or PureWindowsPath(candidate).is_relative_to(LEGACY_ROOT):
            continue  # LM Studio's library is never an owned root
        try:
            if resolved.is_relative_to(Path(candidate).resolve(strict=True)):
                return True
        except (OSError,ValueError):
            continue
    return False
