"""Explicit, hash-verified, side-by-side backend updates. Importing does no I/O."""
import argparse
import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import ssl
import stat
import subprocess
import tarfile
import urllib.parse
import urllib.request
import urllib.error
import uuid
import zipfile

ROOT=Path(r'D:\Codex\strata')
STORE=ROOT/'backend-updates'
REPOS={'llamacpp':'ggml-org/llama.cpp','strata':'Niko1221/Strata'}
MAX_EXPANDED=4*2**30
# Explicit engine/backend/platform variants. The first entry of each engine is
# the existing default and is selected when no variant is named, so every
# saved AMD/Vulkan call keeps its exact behaviour.
VARIANTS={
    ('llamacpp','vulkan'):{'backend':'vulkan','platform':'windows-x64','exe':'llama-server.exe',
        'assets':(r'llama-.*-bin-win-vulkan-x64\.zip',),'dependencies':()},
    ('llamacpp','cuda'):{'backend':'cuda','platform':'windows-x64','exe':'llama-server.exe',
        'assets':(r'llama-.*-bin-win-cuda-12\.4-x64\.zip',),
        'dependencies':((r'cudart-llama-bin-win-cuda-12\.4-x64\.zip',),),
        'driver_minimum':580,'toolchain':'CUDA 12.4'},
    ('strata','hip'):{'backend':'hip','platform':'windows-x86_64','exe':'strata.exe',
        'assets':(r'strata-engine-.*-windows-x86_64-hip-rdna3\.tar\.gz',),'dependencies':()},
    ('strata','cuda'):{'backend':'cuda','platform':'windows-x86_64','exe':'strata-q4-lite.exe',
        'assets':(r'strata-q4-lite-.*-windows-x86_64-cuda-cuda13\.tar\.gz',),'dependencies':(),
        'driver_minimum':580,'toolchain':'CUDA 13'},
}
DEFAULT_VARIANT={'llamacpp':'vulkan','strata':'hip'}


def variants(engine):
    return tuple(backend for (name,backend) in VARIANTS if name==engine)



def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


class TrustedRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,request,fp,code,message,headers,newurl):
        if urllib.parse.urlsplit(newurl).scheme!='https' or urllib.parse.urlsplit(newurl).hostname not in (
                'github.com','release-assets.githubusercontent.com','objects.githubusercontent.com'):
            raise RuntimeError('Update redirect left the official release hosts')
        return super().redirect_request(request,fp,code,message,headers,newurl)


def open_url(url):
    context=ssl.create_default_context()
    try:
        # Reuse the installed runtime's maintained CA bundle. The embedded
        # Python Windows store alone lacks an issuer needed by GitHub's chain.
        import certifi
        context.load_verify_locations(certifi.where())
    except ImportError:
        pass  # Platforms with a complete native store need no extra dependency.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=context),TrustedRedirect()).open(
        urllib.request.Request(url,headers={'User-Agent':'interfence-engine','Accept':'application/vnd.github+json'}),timeout=60)


def _asset(release, pattern, repo):
    for asset in release.get('assets',[]):
        name=asset.get('name','');digest=asset.get('digest') or ''
        if not re.fullmatch(pattern,name):continue
        if not re.fullmatch(r'sha256:[0-9a-f]{64}',digest):continue
        url=asset.get('browser_download_url','')
        if url!=f'https://github.com/{repo}/releases/download/{release.get("tag_name","")}/{name}':continue
        size=asset.get('size')
        if type(size) is not int or not 0<size<2**30:continue
        return {'name':name,'bytes':size,'sha256':digest[7:],'url':url}
    return None


def release_plan(engine,releases,variant=None):
    variant=variant or DEFAULT_VARIANT[engine]
    if (engine,variant) not in VARIANTS:raise RuntimeError('Unknown backend variant: '+str(engine)+'/'+str(variant))
    spec=VARIANTS[(engine,variant)]
    repo=REPOS[engine]
    for release in releases:
        tag=release.get('tag_name','')
        if release.get('draft') or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',tag):continue
        selected=_asset(release,spec['assets'][0],repo)
        if selected is None:continue
        dependencies=[]
        complete=True
        for pattern in spec.get('dependencies',()):
            dependency=_asset(release,pattern[0],repo)
            if dependency is None:
                complete=False;break
            dependencies.append(dependency)
        if not complete:continue
        return {'engine':engine,'variant':variant,'backend':spec['backend'],'platform':spec['platform'],
                'version':tag,'name':selected['name'],'bytes':selected['bytes'],'sha256':selected['sha256'],
                'url':selected['url'],'source':repo,'dependencies':dependencies,
                'executable':spec['exe'],'toolchain':spec.get('toolchain'),
                'driver_minimum':spec.get('driver_minimum'),
                'nightly':bool(release.get('prerelease'))}
    raise RuntimeError('No SHA-256-published Windows package for this backend/GPU was found')



def registry_key(engine,variant=None):
    """Default variants keep their existing registry key; CUDA is side-by-side."""
    variant=variant or DEFAULT_VARIANT[engine]
    return engine if variant==DEFAULT_VARIANT[engine] else engine+'#'+variant


def install_directory(engine,version,variant=None):
    """Side-by-side payload directory per variant; the default path is unchanged."""
    variant=variant or DEFAULT_VARIANT[engine]
    if variant==DEFAULT_VARIANT[engine]:return STORE/engine/version
    return STORE/engine/(version+'-'+variant)


def registry():
    path=STORE/'active.json'
    return json.loads(path.read_text()) if path.exists() else {'active':{},'previous':{}}


def check(engine,variant=None):
    variant=variant or DEFAULT_VARIANT[engine]
    key=registry_key(engine,variant)
    with open_url(f'https://api.github.com/repos/{REPOS[engine]}/releases?per_page=10') as response:
        releases=json.loads(response.read(4*2**20))
    selected=release_plan(engine,releases,variant)
    path=install_directory(engine,selected['version'],variant)/'installed.json'
    return {**selected,'installed':path.is_file(),'active':registry()['active'].get(key),
            'previous':registry().get('previous',{}).get(key),
            'note':('Updates standard llama.cpp profiles only; custom guarded/MTP builds remain pinned.'
                    if engine=='llamacpp' else
                    ('NVIDIA CUDA engine variant; existing HIP/RDNA3 entries, saved models, controller and profiles are preserved.'
                     if selected['backend']=='cuda' else
                     'Windows RDNA3 engine update; saved models, controller and profiles are preserved.'))}


def safe_member(name):
    normalized=name.replace('\\','/')
    path=PurePosixPath(normalized)
    if path.is_absolute() or '..' in path.parts or ':' in normalized:
        raise RuntimeError('Unsafe archive path; package retained for inspection')
    return path


def unpack(archive,destination):
    total=0
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as package:
            for item in package.infolist():
                relative=safe_member(item.filename)
                if stat.S_ISLNK(item.external_attr>>16):raise RuntimeError('Archive link refused')
                total+=item.file_size
                if total>MAX_EXPANDED:raise RuntimeError('Expanded package exceeds limit')
                target=destination/Path(*relative.parts)
                if item.is_dir():target.mkdir(parents=True,exist_ok=True);continue
                target.parent.mkdir(parents=True,exist_ok=True)
                with package.open(item) as source,target.open('xb') as output:shutil.copyfileobj(source,output)
    else:
        with tarfile.open(archive,'r:gz') as package:
            for item in package:
                relative=safe_member(item.name)
                if not(item.isdir() or item.isfile()):raise RuntimeError('Archive links/devices refused')
                total+=item.size
                if total>MAX_EXPANDED:raise RuntimeError('Expanded package exceeds limit')
                target=destination/Path(*relative.parts)
                if item.isdir():target.mkdir(parents=True,exist_ok=True);continue
                target.parent.mkdir(parents=True,exist_ok=True)
                with package.extractfile(item) as source,target.open('xb') as output:shutil.copyfileobj(source,output)


def install(engine,version,variant=None):
    variant=variant or DEFAULT_VARIANT[engine]
    info=check(engine,variant)
    if info['version']!=version:raise RuntimeError('Release changed since review; check again')
    directory=install_directory(engine,version,variant)
    if directory.exists():
        if (directory/'installed.json').is_file():return installed(engine,version,variant)
        raise RuntimeError('Incomplete existing update preserved; inspect before retrying')
    if shutil.disk_usage('C:\\').free<15*2**30 or shutil.disk_usage(ROOT).free<15*2**30+MAX_EXPANDED+info['bytes']:
        raise RuntimeError('Update requires 15 GiB remaining on C/D after complete staging')
    final_directory=directory
    # A network/checksum failure must not leave a permanent per-version lockout.
    # Each explicit retry gets its own owned stage; failed evidence is retained.
    directory=STORE/engine/('.staging-'+version+'-'+uuid.uuid4().hex[:12])
    directory.mkdir(parents=True)
    try:
        (directory/'download-plan.json').write_text(json.dumps({'owner':'interfence-engine backend updater',**info},indent=2)+'\n')
        archive=directory/info['name'];_download(info['url'],info['bytes'],info['sha256'],archive)
        payload=directory/'payload';payload.mkdir();unpack(archive,payload)
        for dependency in info.get('dependencies') or []:
            _download(dependency['url'],dependency['bytes'],dependency['sha256'],directory/dependency['name'])
            unpack(directory/dependency['name'],payload)
        name=info.get('executable') or ('llama-server.exe' if engine=='llamacpp' else 'strata.exe')
        candidates=list(payload.rglob(name))
        if len(candidates)!=1:raise RuntimeError('Expected exactly one backend executable')
        if info.get('backend')=='cuda':
            libraries=sorted({p.name.lower() for p in payload.rglob('*.dll')})
            missing=[required for required in ('cublas64_','cudart64_')
                     if not any(name.lower().startswith(required) for name in libraries)]
            if missing:raise RuntimeError('CUDA package is missing required runtime libraries: '+', '.join(missing))
        relative_exe=candidates[0].relative_to(payload)
        info.update(exe=str(final_directory/'payload'/relative_exe),exe_sha256=sha(candidates[0]),
                    files={str(p.relative_to(payload)):sha(p) for p in payload.rglob('*') if p.is_file()},
                    installed=True,payload=str(final_directory/'payload'))
        (directory/'installed.json').write_text(json.dumps(info,indent=2)+'\n')
        # Reproducible archive, closed and contained in this completed stage.
        archive.unlink()
        for dependency in info.get('dependencies') or []:
            (directory/dependency['name']).unlink()
        directory.rename(final_directory)
        return info
    finally:
        # Keep side-by-side runtime and unique failed stages; never overwrite a
        # current engine, model, profile, credential or previous installed version.
        pass


def _download(url,size,digest,destination):
    """Download with an exact declared size and SHA-256; never trust a redirect."""
    h=hashlib.sha256();count=0
    with open_url(url) as response,destination.open('xb') as output:
        while block:=response.read(2**20):
            count+=len(block)
            if count>size:raise RuntimeError('Update exceeded declared size')
            h.update(block);output.write(block)
    if count!=size or h.hexdigest()!=digest:raise RuntimeError('Publisher checksum verification failed')
    return destination


def installed(engine,version,variant=None):
    if engine not in REPOS or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',version):raise RuntimeError('Invalid backend/version')
    directory=install_directory(engine,version,variant).resolve()
    if not directory.is_relative_to(STORE.resolve()):raise RuntimeError('Update directory escaped owned root')
    info=json.loads((directory/'installed.json').read_text())
    payload=Path(info['payload']).resolve()
    if payload!=directory/'payload' or not Path(info['exe']).resolve().is_relative_to(payload):raise RuntimeError('Invalid installed update paths')
    for name,digest in info['files'].items():
        path=payload/Path(*safe_member(name).parts)
        if not path.resolve().is_relative_to(payload) or sha(path)!=digest:raise RuntimeError('Installed update files changed')
    if sha(info['exe'])!=info['exe_sha256']:raise RuntimeError('Installed executable changed')
    return info


def activate(engine,version=None,rollback=False,variant=None):
    """Called only inside the controller queue, after backend retirement."""
    key=registry_key(engine,variant)
    current=registry()
    target=current.get('previous',{}).get(key) if rollback else {'version':version}
    if target is None:
        if not rollback:raise RuntimeError('No update version selected')
        current['previous'][key]=current['active'].pop(key,None)
    else:
        info=installed(engine,target['version'],variant)
        previous=current['active'].get(key)
        current['active'][key]={'version':info['version'],'exe':info['exe'],'exe_sha256':info['exe_sha256']}
        current['previous'][key]=previous
    STORE.mkdir(parents=True,exist_ok=True)
    temp=STORE/'active.next.json';temp.write_text(json.dumps(current,indent=2)+'\n');os.replace(temp,STORE/'active.json')
    return {'active':current['active'].get(key),'message':'Backend selection updated; next load uses it. No model was loaded.'}


def verify_compatibility(engine,version,catalog,variant=None):
    info=installed(engine,version,variant)
    result=subprocess.run([info['exe'],'--help'],capture_output=True,text=True,timeout=20,
        cwd=info['payload'],creationflags=0x08000000 if os.name=='nt' else 0)
    if result.returncode:raise RuntimeError('Updated backend did not pass its no-model CLI compatibility check')
    help_text=result.stdout+'\n'+result.stderr
    required=set()
    for entry in catalog['models'].values():
        cfg=json.loads(Path(entry['profile']).read_text('utf-8-sig'))
        if cfg.get('engine','strata')!=engine or cfg.get('qwen_guard'):continue
        required.update(arg.split('=')[0] for arg in cfg.get('args',[]) if isinstance(arg,str) and re.fullmatch(r'--?[a-z][a-z0-9-]*',arg.split('=')[0]))
    missing=[flag for flag in sorted(required) if not re.search(r'(?<![\w-])'+re.escape(flag)+r'(?![\w-])',help_text)]
    if missing:raise RuntimeError('Update does not support saved profile options: '+', '.join(missing))
    return info


def runtime_config(config):
    result=copy.deepcopy(config);engine=config.get('engine','strata')
    if engine not in REPOS or config.get('qwen_guard'):return result
    variant=config.get('backend_variant')
    if variant is not None and variant not in variants(engine):
        raise RuntimeError('Unknown backend variant in saved profile: '+str(variant))
    selection=registry()['active'].get(registry_key(engine,variant))
    if not selection:return result
    info=installed(engine,selection['version'],variant)
    old=Path(config['exe']).parent;new=Path(info['exe']).parent
    result.update(exe=info['exe'],exe_sha256=info['exe_sha256'])
    result['lib_dirs']=[str(new/Path(p).relative_to(old)) if Path(p).is_relative_to(old) else p for p in config.get('lib_dirs',[])]
    if engine=='strata':
        hip=list(Path(info['payload']).rglob('amdhip64.dll'))
        if len(hip)==1:result['lib_dirs']=[str(hip[0].parent)]
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=('check','install'))
    parser.add_argument('engine',choices=tuple(REPOS));parser.add_argument('--version')
    parser.add_argument('--variant',choices=('vulkan','hip','cuda'))
    args=parser.parse_args()
    try:
        if args.variant is not None and args.variant not in variants(args.engine):
            raise RuntimeError('Variant '+args.variant+' does not belong to engine '+args.engine)
        result=check(args.engine,args.variant) if args.action=='check' else install(args.engine,args.version or '',args.variant)
        key=registry_key(args.engine,args.variant)
        result.update(active=registry()['active'].get(key),previous=registry().get('previous',{}).get(key))
        print(json.dumps(result))
    except Exception as error:
        if isinstance(error,urllib.error.HTTPError):message=f'Official release server returned HTTP {error.code}; current backend preserved.'
        elif isinstance(error,urllib.error.URLError):message='Could not verify/contact the official release server over HTTPS. Current backend preserved; check the network and retry.'
        else:message=str(error) if isinstance(error,RuntimeError) else type(error).__name__
        print(json.dumps({'error':message}));raise SystemExit(1)


if __name__=='__main__':main()
