"""Pure threshold unit vectors, not a model response, probe or replay."""
import itertools
from reader import ROOT, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as home:
    isolate(home)
    from _cortex_bench_src import jev
    admissions, pruning, a, p = [], [], [], []
    for source,kind,score,boost in itertools.product(['builtin_memory','SEMANTIC','tool'],
            ['semantic','builtin_memory','decision'],[None,0,0.35,0.3501,0.4,0.4001,0.5999,0.6,0.6499,0.65,1],[-0.1,0,0.05]):
        path = jev.admission_path_for(kind,source)
        verdict = jev.map_admission(worth_saving=score,boost=boost,path=path)
        admissions.append(dict(source=source,kind=kind,score=score or 0.0,available=score is not None,boost=boost))
        a.append(dict(path=path.label,branch=verdict,audit=path.audit))
    for state,choice,available,confidence,pair,harmful,evidence in itertools.product(['active','cold'],
            [*jev.PRUNING_ACTIONS,'unknown'],[True,False],[-0.1,0.8,1.2],[(0.5999,0.59),(0.6,0.5999),(0.8,0.6)],
            [0.5999,0.6],[False,True]):
        useful,foundational=pair
        point=dict(state=state,choice=choice,available=available,confidence=confidence,useful=useful,
                   foundational=foundational,harmful=harmful,evidence=evidence)
        pruning.append(point)
        values=dict(still_useful=useful,foundational=foundational,harmful=harmful,action=(choice,confidence))
        expected=jev.map_pruning(values if available else {},state=state,harm_evidence=evidence)
        guard=expected['rule']
        if guard.startswith(('foundational ','still_useful ')):
            guard=guard.split()[0]
        p.append(dict(branch=expected['action'],confidence=expected['confidence'],guard=guard))
    def run(data):
        return subprocess.run([ROOT/'cortex-bin','--policy-grid'],input=json.dumps(data),text=True,
                              capture_output=True,env=dict(PATH='',HOME=home),timeout=10)
    proc=run(dict(admission=admissions,pruning=pruning))
    assert proc.returncode==0 and not proc.stderr, proc.returncode
    got=json.loads(proc.stdout)
    for key,items in [('admission',a),('pruning',p)]:
        for idx,(actual,expected) in enumerate(zip(got[key],items,strict=True)):
            assert actual==expected,(key,idx,actual,expected)
    for payload in [dict(admission=[{}],pruning=[]),dict(admission=[],pruning=pruning*2)]:
        refused=run(payload)
        assert refused.returncode==2 and not refused.stdout
    print(len(a),'admission and',len(p),'pruning policy points; no judge execution or model evidence')
