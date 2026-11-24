"""Behavior-only cache oracle; no model-written assertions or private cache state used."""
import importlib.util, json, pathlib, random, sys
path=pathlib.Path(sys.argv[1]);spec=importlib.util.spec_from_file_location('generated_cache',path)
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class Clock:
    now=0.;calls=0
    def __call__(self):self.calls+=1;return self.now
r=random.Random(431204);count=0
for capacity in (1,2,5,11):
    for ttl in (.5,1.,3.5):
        clock=Clock();cache=module.ExpiringLRUCache(capacity,ttl,clock);events={};order=[]
        for i in range(1500):
            clock.now+=r.choice([0.,0.,.25,.5,1.,2.])
            key=r.randrange(18);op=r.choice(['get','put','contains','pop','len','clear'])
            if op!='clear':
                order=[k for k in order if events[k][1]>clock.now]
                events={k:events[k] for k in order}
            calls=clock.calls
            if op=='put':
                value=r.randrange(-100,101);expected=None
                if key in order:order.remove(key)
                order.append(key);events[key]=(value,clock.now+ttl)
                if len(order)>capacity:del events[order.pop(0)]
                actual=cache.put(key,value)
            elif op=='get':
                expected=events.get(key,('missing',0))[0];actual=cache.get(key,'missing')
                if key in order:order.remove(key);order.append(key)
            elif op=='contains':expected=key in events;actual=key in cache
            elif op=='pop':
                expected=events.pop(key,('missing',0))[0];actual=cache.pop(key,'missing')
                if key in order:order.remove(key)
            elif op=='len':expected=len(events);actual=len(cache)
            else:expected=None;actual=cache.clear();order=[];events={}
            assert actual==expected,(capacity,ttl,i,op,key,actual,expected)
            if op!='clear':assert clock.calls-calls==1,('clock samples',op,clock.calls-calls)
            count+=1
print(json.dumps({'passed':True,'random_operations':count,'capacities':[1,2,5,11],'ttls':[.5,1.,3.5],'independent':True}))
