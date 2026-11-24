"""Bounded read-pattern comparison for the rejected preservation archive; original remains read-only."""
import ctypes,hashlib,json,msvcrt,os,pathlib,stat,tarfile
import inspect_retired_wsl as w
kernel=ctypes.WinDLL('kernel32',use_last_error=True)
kernel.CreateFileW.argtypes=[w.wintypes.LPCWSTR,w.wintypes.DWORD,w.wintypes.DWORD,ctypes.c_void_p,w.wintypes.DWORD,w.wintypes.DWORD,w.wintypes.HANDLE];kernel.CreateFileW.restype=w.wintypes.HANDLE
h=kernel.CreateFileW(str(w.IMAGE),0x80000000,1,None,3,0x80,None)
if h==ctypes.c_void_p(-1).value:raise ctypes.WinError(ctypes.get_last_error())
with os.fdopen(msvcrt.open_osfhandle(h,os.O_RDONLY|os.O_BINARY),'rb') as fh:
    class Named:
        name=str(w.IMAGE)
        def __getattr__(self,k):return getattr(fh,k)
    disk=w.VHDX(Named());fs=w.ExtFS(disk)
    def read(node,block):
        result=[]
        with node.open() as f:
            while x:=f.read(block):result.append(x)
        return b''.join(result)
    names=['/opt/lean-venv/lib/python3.12/site-packages/mpmath/libmp/libhyper.py',
           '/opt/lean-venv/lib/python3.12/site-packages/pillow.libs/libXau-154567c4.so.6.0.0']
    result=[]
    for name in names:
        node=fs.get(name);entries={}
        for block in (4096,16384,4*1024*1024):
            data=read(node,block);entries[block]={'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}
            if name.endswith('.py'):
                (w.ROOT/'research'/f'wsl-libhyper-read-{block}.py').write_bytes(data)
        result.append(dict(path=name,inode=node.inum,size=node.size,blocks=entries,extents=list(node.dataruns())))
    archive=pathlib.Path(r'F:\Lean-AMD\evidence\retired-lean-wsl-unique-preservation.tar.gz')
    with tarfile.open(archive,'r:gz') as t:
        for member in t:
            if member.isfile():
                original=read(fs.get('/'+member.name),4*1024*1024)
                archived=t.extractfile(member).read()
                if original!=archived:
                    at=next((i for i,(a,b) in enumerate(zip(original,archived)) if a!=b),min(len(original),len(archived)))
                    witness=dict(path=member.name,originalBytes=len(original),archiveBytes=len(archived),firstDifference=at,originalSHA256=hashlib.sha256(original).hexdigest(),archiveSHA256=hashlib.sha256(archived).hexdigest())
                    a=original[max(0,at-128):at+4096];b=archived[max(0,at-128):at+4096]
                    (w.ROOT/'research'/'wsl-reader-original-witness.bin').write_bytes(a)
                    (w.ROOT/'research'/'wsl-reader-archive-witness.bin').write_bytes(b)
                    result.append(witness);break
    out=pathlib.Path(r'F:\Lean-AMD\evidence\strata-wsl-reader-diagnostic.json');out.write_text(json.dumps(result,indent=2));print(json.dumps(result,indent=2))
