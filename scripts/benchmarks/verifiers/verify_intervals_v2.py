"""Same frozen oracle assertions; allow isinstance and typing-only annotations."""
import itertools, json, pathlib, random, sys
scope={'__builtins__':{'sorted':sorted,'list':list,'tuple':tuple,'min':min,'max':max,'len':len,'range':range,'enumerate':enumerate,'zip':zip,'reversed':reversed,'bool':bool,'int':int,'float':float,'set':set,'isinstance':isinstance}}
def typing_import(name, globals=None, locals=None, fromlist=(), level=0):
    if name != 'typing' or level:raise ImportError('Only typing annotations are permitted')
    return __import__(name,globals,locals,fromlist,level)
scope['__builtins__']['__import__']=typing_import
exec(compile(pathlib.Path(sys.argv[1]).read_text(),'<generated>','exec'),scope)
r=random.Random(75294)
def union_reference(xs):
    events=sorted(xs)
    out=[]
    for lo,hi in events:
        if out and lo<=out[-1][1]:out[-1]=(out[-1][0],max(out[-1][1],hi))
        else:out.append((lo,hi))
    return out
def cells(xs):return {x for lo,hi in xs for x in range(lo,hi)}
for i in range(600):
    base=[tuple(sorted((r.randrange(-25,26),r.randrange(-25,26)))) for _ in range(r.randrange(20))]
    cuts=[tuple(sorted((r.randrange(-30,31),r.randrange(-30,31)))) for _ in range(r.randrange(20))]
    copy=base[:];copycuts=cuts[:]
    merged=scope['merge_intervals'](base)
    assert merged==union_reference(base),('merge',i,base,merged)
    sub=scope['subtract_intervals'](base,cuts)
    assert cells(sub)==cells(base)-cells(cuts),('subtract',i,base,cuts,sub)
    assert all(lo<hi for lo,hi in sub) and all(sub[j][1]<=sub[j+1][0] for j in range(len(sub)-1)),('normalization',i,sub)
    assert copy==base and copycuts==cuts,('mutation',i)
assert scope['subtract_intervals']([(0,10**15)],[(1,10**15-1)])==[(0,1),(10**15-1,10**15)]
print(json.dumps({'passed':True,'randomized_cases':600,'large_endpoint_check':True,'scope':'Standalone interval coding; not native OpenCode or occupied-context acceptance'}))
