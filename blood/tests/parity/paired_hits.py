"""P-PROV-03: exact binary paired bootstrap decisions and intervals."""
import json, random, tempfile
from schema import isolate
from refusal import invoke
with tempfile.TemporaryDirectory() as home:
    isolate(home)
    from _cortex_bench_src.bootstrap_gate import from_hits
    rng=random.Random(904)
    cases=[('',''),('01','1'),('0'*29,'1'*29),('0'*30,'1'*30),('1'*30,'1'*30),('1'*31,'0'*31)]
    for n in (30,31,32,60,64,90,101,257):
        for chance in (0.15,0.5,0.85):
            cases.append((''.join(rng.choices('01',k=n)),''.join('1' if rng.random()<chance else '0' for _ in range(n))))
    for a,b in cases:
        expected=from_hits(list(map(int,a)),list(map(int,b)))
        actual=json.loads(invoke('--paired-hits',a,b))
        for key,val in actual.items():
            assert val==getattr(expected,key),(key,len(a),val,getattr(expected,key))
    print('paired decisions, reasons and exact intervals matched',len(cases))
