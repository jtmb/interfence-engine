"""Location handling for private native clients; no service or inference actions."""
import os
from pathlib import Path, PureWindowsPath


def environment(directory, inherited=None):
    root=Path(directory).resolve(strict=True)
    if not root.is_dir():raise ValueError('Native fixture must be a directory')
    env=dict(os.environ if inherited is None else inherited)
    # OpenCode uses the logical PWD, not only subprocess cwd, for its Location.
    env.update(PWD=str(root),TMP=str(root/'tmp'),TEMP=str(root/'tmp'),TMPDIR=str(root/'tmp'),
        PYTHONDONTWRITEBYTECODE='1',NODE_COMPILE_CACHE=str(root/'tmp/node-compile-cache'))
    return env


def wsl_path(directory):
    path=PureWindowsPath(str(directory))
    if not path.is_absolute() or len(path.drive)!=2 or path.drive[1]!=':':
        raise ValueError('Expected an absolute Windows drive path')
    if '..' in path.parts:raise ValueError('Parent traversal is not a fixture path')
    return '/mnt/'+path.drive[0].lower()+'/'+ '/'.join(path.parts[1:])
