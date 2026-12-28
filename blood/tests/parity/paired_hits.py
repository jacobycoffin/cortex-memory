"""P-PROV-03: exact binary paired bootstrap decisions and intervals."""
import json, math, random, tempfile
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
    from _cortex_bench_src.bootstrap_gate import paired_gate
    for n in (0, 1, 29, 30, 61, 101):
        for shift in (-0.75,0,0.75):
            a = [round(rng.random(), 5) for _ in range(n)]
            b = [round(rng.random()+shift, 5) for _ in range(n)]
            csv = lambda xs: ','.join(f'{x:.5f}' for x in xs)
            expected = paired_gate(a,b)
            actual = json.loads(invoke('--paired-values',csv(a),csv(b)))
            for key,val in actual.items():
                # Python 3.12+ uses compensated sum for the mean. Bootstrap
                # endpoints still use the oracle's explicit accumulation loop.
                if key == 'mean_delta':
                    assert math.isclose(val, expected.mean_delta, abs_tol=1e-14, rel_tol=1e-14)
                else:
                    assert val == getattr(expected,key), (key,n,val,getattr(expected,key))
    for bad in ('nan','1e5','1.0000000001','-0.0'):
        invoke('--paired-values',bad,'1',code=1)
    print('paired decimal metrics matched 18 cases')
