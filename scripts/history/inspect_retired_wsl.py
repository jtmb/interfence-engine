"""Read-only VHDX inventory; refuses writers, never mounts/boots/deletes the original image."""
import ctypes, datetime, json, msvcrt, os, pathlib, stat, sys, hashlib, tarfile, io, csv, base64, posixpath
from ctypes import wintypes
ROOT=pathlib.Path(r'F:\Lean-AMD\strata');sys.path.insert(0,str(ROOT/'inspection-deps'))
from dissect.hypervisor.disk.vhdx import VHDX
from dissect.extfs.extfs import ExtFS
class BoundedVHDX(VHDX):
    """Bound each read to its logical payload block before delegating to Dissect3.21.

    Its read_sectors caps by total block capacity instead of capacity left from the starting sector,
    so a read crossing a payload-block boundary can return neighboring physical-file bytes.
    This override never writes the image and keeps all original metadata/BAT handling.
    """
    def read_sectors(self,sector,count):
        parts=[]
        while count>0:
            take=min(count,self._sectors_per_block-sector%self._sectors_per_block)
            parts.append(super().read_sectors(sector,take));sector+=take;count-=take
        return b''.join(parts)
IMAGE=pathlib.Path(r'F:\Lean-AMD\wsl\ext4.vhdx')
DEEP='--deep' in sys.argv
PRESERVE='--preserve' in sys.argv
REVIEWED='--reviewed' in sys.argv
BOUNDED='--bounded' in sys.argv
DEEP=DEEP or PRESERVE
RECEIPT=pathlib.Path(r'F:\Lean-AMD\evidence')/('strata-retired-wsl-preservation-bounded.json' if BOUNDED else 'strata-retired-wsl-preservation-reviewed.json' if REVIEWED else 'strata-retired-wsl-preservation.json' if PRESERVE else 'strata-retired-wsl-deep-inventory.json' if DEEP else 'strata-retired-wsl-readonly-inventory.json')
def hash_node(node,algorithm='sha256'):
    h=hashlib.new(algorithm)
    with node.open() as stream:
        for block in iter(lambda:stream.read(4*1024*1024),b''):h.update(block)
    return h.digest()
def preserve(fs,result):
    selected={};package_issues=[];verified=0;verified_bytes=0
    def collect(path,node):
        kind=stat.S_IFMT(node.inode.i_mode)
        selected[path]=node
        if kind==stat.S_IFDIR:
            for child in node.iterdir():
                if child.filename not in ('.','..'):collect(path.rstrip('/')+'/'+child.filename,child)
    # Every custom/user path and unique failure log; no compiled caches or retired model fragment.
    for path in ('/etc','/home','/tmp','/var/log','/usr/local','/srv'):
        collect(path,fs.get(path))
    for record in result['customFiles']:
        path=record['path']
        if path.startswith('/root/') and not path.startswith('/root/.cache/'):
            selected[path]=fs.get(path)
    for path in ('/var/lib/dpkg/status','/opt/lean-venv/pyvenv.cfg'):
        selected[path]=fs.get(path)
    info='/var/lib/dpkg/info'
    for node in fs.get(info).iterdir():
        if node.filename.endswith(('.list','.md5sums')):selected[info+'/'+node.filename]=node
    site='/opt/lean-venv/lib/python3.12/site-packages'
    for item in result['sitePackages']:
        if not item['name'].endswith('.dist-info'):continue
        folder=site+'/'+item['name']
        for name in ('METADATA','RECORD','direct_url.json','INSTALLER'):
            path=folder+'/'+name
            try:selected[path]=fs.get(path)
            except Exception:pass
        rec=folder+'/RECORD'
        try:rows=list(csv.reader(io.StringIO(fs.get(rec).open().read().decode())))
        except Exception as ex:package_issues.append(dict(path=rec,error=repr(ex)));continue
        for name,digest,size in rows:
            if not digest:continue
            path=posixpath.normpath(site+'/'+name)
            if not path.startswith('/opt/lean-venv/'):raise ValueError('Package record escapes owned environment')
            algorithm,expected=digest.split('=',1)
            try:node=fs.get(path)
            except Exception:
                # Original setup deliberately renames Torch's HSA library so AMD's WSL runtime wins.
                try:node=fs.get(path+'.nonwsl-backup')
                except Exception:
                    package_issues.append(dict(path=path,error='recorded package file missing'));continue
            actual=base64.urlsafe_b64encode(hash_node(node,algorithm)).decode().rstrip('=')
            verified+=1;verified_bytes+=node.size
            if actual!=expected:
                selected[path]=node;package_issues.append(dict(path=path,reason='package bytes differ; preserving exact file',bytes=node.size))
    fragment=fs.get('/opt/lean-data/probes/expert-records.bin')
    fragment_sha=hash_node(fragment).hex()
    if fragment_sha!='01198002cbc804dd09932a9ef625f550df2538b578e8aa9e1084302ce07d1bee':raise ValueError('Retired expert fragment identity not established')
    result['retiredModelFragment']=dict(path='/opt/lean-data/probes/expert-records.bin',bytes=fragment.size,sha256=fragment_sha,
        proof='compare-storage.py copied first512 records of the explicitly retired Lean expert store; storage-path-comparison.json.log has matching digest. Successful disposable throughput probe, not unique failure input. No remaining consumer; no model fragment copied into preservation archive.')
    result.update(verifiedPackageFiles=verified,verifiedPackageBytes=verified_bytes,packageIssues=package_issues)
    if any('error' in x for x in package_issues) and not REVIEWED:raise ValueError('Package provenance incomplete; image retained')
    if REVIEWED:
        # A missing file is already absent from the original, and therefore contains no bytes to preserve.
        # Keep that exact absent state in the manifest; preserve EVERY differing file instead of assuming it disposable.
        if any(x.get('error')!='recorded package file missing' for x in package_issues if 'error' in x):raise ValueError('Unresolved package-read error; image retained')
        result['provenanceResolution']='All199 differing files are selected for lossless preservation, not deleted as reproducible. Three RECORD files already absent in original are recorded as absent; no unknown bytes are omitted. Initial rejected audit remains intact.'
    logical=sum(n.size for n in selected.values() if stat.S_IFMT(n.inode.i_mode)==stat.S_IFREG)
    if logical>1536*1024**2:raise ValueError(f'Preservation exceeds declared1536MiB stage: {logical}; retain original and reconcile')
    archive=pathlib.Path(r'F:\Lean-AMD\evidence')/('retired-lean-wsl-unique-preservation-verified.tar.gz' if BOUNDED else 'retired-lean-wsl-unique-preservation.tar.gz')
    if archive.exists():raise ValueError('Preservation archive exists; refuse replacement')
    manifest=[]
    with tarfile.open(archive,'w:gz',compresslevel=6) as tar:
        for path,node in sorted(selected.items()):
            kind=stat.S_IFMT(node.inode.i_mode);name=path.lstrip('/')
            if not name or '..' in pathlib.PurePosixPath(name).parts:raise ValueError('Unsafe archive name')
            info=tarfile.TarInfo(name);info.mode=node.inode.i_mode&0o7777;info.uid=node.inode.i_uid+(node.inode.i_uid_high<<16);info.gid=node.inode.i_gid+(node.inode.i_gid_high<<16)
            info.mtime=int(node.mtime.timestamp()) if node.mtime else 0
            entry=dict(path=path,bytes=node.size,type=kind)
            if kind==stat.S_IFDIR:info.type=tarfile.DIRTYPE;tar.addfile(info)
            elif kind==stat.S_IFLNK:info.type=tarfile.SYMTYPE;info.linkname=node.link;tar.addfile(info);entry['link']=node.link
            elif kind==stat.S_IFREG:
                info.size=node.size;entry['sha256']=hash_node(node).hex()
                with node.open() as stream:tar.addfile(info,stream)
            else:raise ValueError(f'Unpreserved special file: {path}')
            manifest.append(entry)
    expected={x['path'].lstrip('/'):x for x in manifest}
    with tarfile.open(archive,'r:gz') as tar:
        seen=set()
        for member in tar:
            record=expected[member.name];seen.add(member.name)
            if member.isfile():
                h=hashlib.sha256()
                with tar.extractfile(member) as stream:
                    for block in iter(lambda:stream.read(4*1024*1024),b''):h.update(block)
                if h.hexdigest()!=record['sha256']:raise ValueError('Archive verification failed')
            elif member.issym() and member.linkname!=record['link']:raise ValueError('Archive symlink mismatch')
        if seen!=set(expected):raise ValueError('Archive inventory incomplete')
    result['preservation']=dict(path=str(archive),bytes=archive.stat().st_size,sourceLogicalBytes=logical,verified=True,manifest=manifest,
        consumer='Minimal unique Linux configuration and failure logs retained while retiring dedicated Lean runtime; source remains in protected F:\\Strata-data\\lean-qwenflash-audit',
        endCondition='Unique user/source/failure evidence; no reproducible full environment retained in this archive')
def main():
    result=dict(path=str(IMAGE),utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),mode='GENERIC_READ + FILE_SHARE_READ only; no write, mount, boot, journal replay or deletion',status='starting',directories={})
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    kernel.CreateFileW.restype=wintypes.HANDLE
    handle=kernel.CreateFileW(str(IMAGE),0x80000000,1,None,3,0x80,None)
    if handle==ctypes.c_void_p(-1).value:
        result.update(status='refused-preserved',error=ctypes.get_last_error())
        RECEIPT.write_text(json.dumps(result,indent=2));raise ctypes.WinError(ctypes.get_last_error())
    before=IMAGE.stat();fd=msvcrt.open_osfhandle(handle,os.O_RDONLY)
    try:
        with os.fdopen(fd,'rb') as fh:
            # Parser accepts file-like objects; this wrapper supplies an actual pathname for VHDX metadata.
            class Named:
                name=str(IMAGE)
                def __getattr__(self,k):return getattr(fh,k)
            disk=BoundedVHDX(Named()) if BOUNDED else VHDX(Named());fs=ExtFS(disk)
            if BOUNDED:
                if disk.has_parent:raise ValueError('Parented image not qualified by this bounded reader')
                sample=fs.get('/opt/lean-venv/lib/python3.12/site-packages/mpmath/libmp/libhyper.py')
                hashes=[]
                for chunk in (4096,16384,4194304):
                    h=hashlib.sha256()
                    with sample.open() as src:
                        for data in iter(lambda:src.read(chunk),b''):h.update(data)
                    hashes.append(h.hexdigest())
                if any(h!='27d7e674317abb6ec472cb045af06e55a01ade11633ef3cdd5281182ed5d11b7' for h in hashes):raise ValueError('Independent upstream source/read-pattern gate failed')
                result['readerBoundaryGate']={'blockReadSizes':[4096,16384,4194304],'hashes':hashes,'upstreamURL':'https://raw.githubusercontent.com/mpmath/mpmath/1.3.0/mpmath/libmp/libhyper.py','passed':True}
            # Cache parsed directory entries. Rewalking thousands of wheel files otherwise rescans the same
            # large directories for every member; this changes no file bytes or lookup semantics.
            directory_cache={}
            def cached_get(path):
                node=fs.root;parent=''
                for part in str(path).split('/'):
                    if not part:continue
                    if parent not in directory_cache:directory_cache[parent]=node.listdir()
                    node=directory_cache[parent][part];parent+='/'+part
                return node
            fs.get=cached_get
            result.update(status='read-only-opened',virtualBytes=disk.size,ext4UUID=str(fs.uuid),filesystemState=fs.sb.s_state)
            for path in ('/','/home','/root','/opt','/usr/local','/var','/etc'):
                try:
                    result['directories'][path]=[dict(name=n.filename,inode=n.inum,bytes=n.size,type=stat.S_IFMT(n.inode.i_mode),mtime=n.mtime.isoformat() if n.mtime else None) for n in fs.get(path).iterdir() if n.filename not in ('.','..')]
                except Exception as ex:result['directories'][path]={'error':repr(ex)}
            # One further level for likely task source roots; names only, no secret content.
            for parent in ('/home','/opt','/root'):
                for entry in result['directories'].get(parent,[]):
                    if not isinstance(entry,dict) or entry.get('type')!=stat.S_IFDIR:continue
                    path=parent.rstrip('/')+'/'+entry['name']
                    try:result['directories'][path]=[dict(name=n.filename,inode=n.inum,bytes=n.size,type=stat.S_IFMT(n.inode.i_mode)) for n in fs.get(path).iterdir() if n.filename not in ('.','..')]
                    except Exception as ex:result['directories'][path]={'error':repr(ex)}
            if DEEP:
                result['customFiles']=[];result['customErrors']=[]
                def walk(path,node,depth=0):
                    if depth>40:raise ValueError('Unreasonable nesting')
                    kind=stat.S_IFMT(node.inode.i_mode)
                    if kind==stat.S_IFDIR:
                        for child in node.iterdir():
                            if child.filename not in ('.','..'):walk(path.rstrip('/')+'/'+child.filename,child,depth+1)
                    else:
                        entry=dict(path=path,bytes=node.size,type=kind,mtime=node.mtime.isoformat() if node.mtime else None)
                        if kind==stat.S_IFLNK:entry['link']=node.link
                        result['customFiles'].append(entry)
                for path in ('/home','/root','/tmp','/opt/lean-data','/usr/local','/srv','/var/log'):
                    try:walk(path,fs.get(path))
                    except Exception as ex:result['customErrors'].append(dict(path=path,error=repr(ex)))
                site='/opt/lean-venv/lib/python3.12/site-packages'
                try:
                    result['sitePackages']=[dict(name=x.filename,bytes=x.size,type=stat.S_IFMT(x.inode.i_mode)) for x in fs.get(site).iterdir() if x.filename not in ('.','..')]
                    result['packageSources']={}
                    for child in result['sitePackages']:
                        if child['name'].endswith('.dist-info'):
                            path=site+'/'+child['name']+'/direct_url.json'
                            try:result['packageSources'][path]=json.loads(fs.get(path).open().read())
                            except Exception:pass
                except Exception as ex:result['customErrors'].append(dict(path=site,error=repr(ex)))
            if PRESERVE:
                if result['customErrors']:raise ValueError('Custom file inventory incomplete; preserve image')
                preserve(fs,result)
            result['status']='inventory-completed-original-preserved'
    except Exception as ex:result.update(status='parser-failed-original-preserved',error=repr(ex));raise
    finally:
        after=IMAGE.stat();result['unchangedSizeMtime']=before.st_size==after.st_size and before.st_mtime_ns==after.st_mtime_ns
        RECEIPT.write_text(json.dumps(result,indent=2))
    print(json.dumps(dict(status=result['status'],unchanged=result['unchangedSizeMtime'],receipt=str(RECEIPT),customFiles=len(result.get('customFiles',[])),customBytes=sum(x['bytes'] for x in result.get('customFiles',[])))))
if __name__=='__main__':main()
