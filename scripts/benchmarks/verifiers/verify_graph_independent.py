"""Exhaustive-order and Floyd-Warshall checks independent of generated graph algorithms."""
import copy, importlib.util,itertools,json,pathlib,random,sys
p=pathlib.Path(sys.argv[1]);sp=importlib.util.spec_from_file_location('generated_graph',p);m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m)
r=random.Random(17082);tested=0
for i in range(350):
    nodes=list('abcdef')[:r.randrange(1,7)];g={x:[] for x in nodes}
    for u in nodes:
        for v in nodes:
            if r.random()<.3:g[u].append((v,r.randrange(15)))
    before=copy.deepcopy(g);source=r.choice(nodes+['absent']);allnodes=set(nodes+[source]);dist={(a,b):(0 if a==b else float('inf')) for a in allnodes for b in allnodes}
    for u,edges in g.items():
        for v,w in edges:dist[u,v]=min(dist[u,v],w)
    for k in allnodes:
        for u in allnodes:
            for v in allnodes:dist[u,v]=min(dist[u,v],dist[u,k]+dist[k,v])
    expected={v:dist[source,v] for v in allnodes if dist[source,v]!=float('inf')}
    assert m.shortest_paths(g,source)==expected,('shortest',i,g,source)
    assert g==before,('mutation',i)
    tested+=1
for g in ({'x':[('x',-1)]},{'s':[],'unreachable':[('u',-1)]}):
    try:m.shortest_paths(g,'s')
    except ValueError:pass
    else:raise AssertionError('negative edge accepted')
assert m.shortest_paths({'a':[('b',3)]},'a')=={'a':0,'b':3}
for i in range(240):
    nodes=list('abcde')[:r.randrange(6)];g={u:[] for u in nodes}
    for u in nodes:
        for v in nodes:
            if r.random()<.22:g[u].extend([v]*r.choice([1,2]))
    before=copy.deepcopy(g);edges=[(u,v) for u,vs in g.items() for v in vs]
    expected=next((list(order) for order in itertools.permutations(sorted(nodes)) if all(order.index(u)<order.index(v) for u,v in edges)),None)
    try:actual=m.topological_sort(g)
    except ValueError:
        assert expected is None,('false cycle',i,g)
    else:assert actual==expected,('toposort',i,g,actual,expected)
    assert g==before,('mutation',i)
    tested+=1
assert m.topological_sort({'a':['c','c'],'b':['c']})==['a','b','c']
print(json.dumps({'passed':True,'random_graph_cases':tested,'negative_unreachable_edge_checks':True,'lexical_order_exhaustive_oracle':True}))
