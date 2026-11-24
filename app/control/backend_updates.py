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


def release_plan(engine,releases):
    repo=REPOS[engine]
    pattern=(r'llama-.*-bin-win-vulkan-x64\.zip' if engine=='llamacpp' else
             r'strata-engine-.*-windows-x86_64-hip-rdna3\.tar\.gz')
    for release in releases:
        tag=release.get('tag_name','')
        if release.get('draft') or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',tag):continue
        for asset in release.get('assets',[]):
            name=asset.get('name','');digest=asset.get('digest') or ''
            if not re.fullmatch(pattern,name):continue
            if not re.fullmatch(r'sha256:[0-9a-f]{64}',digest):continue
            url=asset.get('browser_download_url','')
            if url!=f'https://github.com/{repo}/releases/download/{tag}/{name}':continue
            size=asset.get('size')
            if type(size) is not int or not 0<size<2**30:continue
            return {'engine':engine,'version':tag,'name':name,'bytes':size,'sha256':digest[7:],
                    'url':url,'source':repo,'nightly':bool(release.get('prerelease'))}
    raise RuntimeError('No SHA-256-published Windows package for this backend/GPU was found')


def registry():
    path=STORE/'active.json'
    return json.loads(path.read_text()) if path.exists() else {'active':{},'previous':{}}


def check(engine):
    with open_url(f'https://api.github.com/repos/{REPOS[engine]}/releases?per_page=10') as response:
        releases=json.loads(response.read(4*2**20))
    selected=release_plan(engine,releases)
    path=STORE/engine/selected['version']/'installed.json'
    return {**selected,'installed':path.is_file(),'active':registry()['active'].get(engine),
            'previous':registry().get('previous',{}).get(engine),
            'note':('Updates standard llama.cpp profiles only; custom guarded/MTP builds remain pinned.'
                    if engine=='llamacpp' else 'Windows RDNA3 engine update; saved models, controller and profiles are preserved.')}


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


def install(engine,version):
    info=check(engine)
    if info['version']!=version:raise RuntimeError('Release changed since review; check again')
    directory=STORE/engine/version
    if directory.exists():
        if (directory/'installed.json').is_file():return installed(engine,version)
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
        archive=directory/info['name'];h=hashlib.sha256();count=0
        with open_url(info['url']) as response,archive.open('xb') as output:
            while block:=response.read(2**20):
                count+=len(block)
                if count>info['bytes']:raise RuntimeError('Update exceeded declared size')
                h.update(block);output.write(block)
        if count!=info['bytes'] or h.hexdigest()!=info['sha256']:raise RuntimeError('Publisher checksum verification failed')
        payload=directory/'payload';payload.mkdir();unpack(archive,payload)
        name='llama-server.exe' if engine=='llamacpp' else 'strata.exe'
        candidates=list(payload.rglob(name))
        if len(candidates)!=1:raise RuntimeError('Expected exactly one backend executable')
        relative_exe=candidates[0].relative_to(payload)
        info.update(exe=str(final_directory/'payload'/relative_exe),exe_sha256=sha(candidates[0]),
                    files={str(p.relative_to(payload)):sha(p) for p in payload.rglob('*') if p.is_file()},
                    installed=True,payload=str(final_directory/'payload'))
        (directory/'installed.json').write_text(json.dumps(info,indent=2)+'\n')
        # Reproducible archive, closed and contained in this completed stage.
        archive.unlink()
        directory.rename(final_directory)
        return info
    finally:
        # Keep side-by-side runtime and unique failed stages; never overwrite a
        # current engine, model, profile, credential or previous installed version.
        pass


def installed(engine,version):
    if engine not in REPOS or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',version):raise RuntimeError('Invalid backend/version')
    directory=(STORE/engine/version).resolve()
    if not directory.is_relative_to(STORE.resolve()):raise RuntimeError('Update directory escaped owned root')
    info=json.loads((directory/'installed.json').read_text())
    payload=Path(info['payload']).resolve()
    if payload!=directory/'payload' or not Path(info['exe']).resolve().is_relative_to(payload):raise RuntimeError('Invalid installed update paths')
    for name,digest in info['files'].items():
        path=payload/Path(*safe_member(name).parts)
        if not path.resolve().is_relative_to(payload) or sha(path)!=digest:raise RuntimeError('Installed update files changed')
    if sha(info['exe'])!=info['exe_sha256']:raise RuntimeError('Installed executable changed')
    return info


def activate(engine,version=None,rollback=False):
    """Called only inside the controller queue, after backend retirement."""
    current=registry()
    target=current.get('previous',{}).get(engine) if rollback else {'version':version}
    if target is None:
        if not rollback:raise RuntimeError('No update version selected')
        current['previous'][engine]=current['active'].pop(engine,None)
    else:
        info=installed(engine,target['version'])
        previous=current['active'].get(engine)
        current['active'][engine]={'version':info['version'],'exe':info['exe'],'exe_sha256':info['exe_sha256']}
        current['previous'][engine]=previous
    STORE.mkdir(parents=True,exist_ok=True)
    temp=STORE/'active.next.json';temp.write_text(json.dumps(current,indent=2)+'\n');os.replace(temp,STORE/'active.json')
    return {'active':current['active'].get(engine),'message':'Backend selection updated; next load uses it. No model was loaded.'}


def verify_compatibility(engine,version,catalog):
    info=installed(engine,version)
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
    selection=registry()['active'].get(engine)
    if not selection:return result
    info=installed(engine,selection['version'])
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
    args=parser.parse_args()
    try:
        result=check(args.engine) if args.action=='check' else install(args.engine,args.version or '')
        result.update(active=registry()['active'].get(args.engine),previous=registry().get('previous',{}).get(args.engine))
        print(json.dumps(result))
    except Exception as error:
        if isinstance(error,urllib.error.HTTPError):message=f'Official release server returned HTTP {error.code}; current backend preserved.'
        elif isinstance(error,urllib.error.URLError):message='Could not verify/contact the official release server over HTTPS. Current backend preserved; check the network and retry.'
        else:message=str(error) if isinstance(error,RuntimeError) else type(error).__name__
        print(json.dumps({'error':message}));raise SystemExit(1)


if __name__=='__main__':main()
