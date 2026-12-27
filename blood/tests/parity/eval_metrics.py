"""Paired synthetic aggregate checks, no private labels or policy changes."""
from copy import deepcopy
import json
import os
import random
import runpy
import subprocess
import sys
from reader import isolate, read, tempfile, Path

with tempfile.TemporaryDirectory() as home:
    db=Path(home)/'evaluation.db'
    s=isolate(home)(db)
    db.chmod(0o600)
    before=s._conn.serialize()
    scripts=Path(os.environ['CORTEX_SRC'])/'scripts'
    def load(name):
        return runpy.run_path(str(scripts/(name+'.py')))
    auc1=load('abstention_features')['auc']
    auc2=load('abstention_metacog')['auc']
    rng=random.Random(71)
    for n in range(41):
        values=[(rng.randint(-3,3)/3,rng.choice([True,False])) for _ in range(n)]
        score, = read(db,'abstention-auc',json.dumps(values))
        assert abs(score-auc1(values))<1e-12 and abs(score-auc2(values))<1e-12
    for bad in ('{}','[[true,false]]','[[1,1]]','[[1e999,true]]'):
        read(db,'abstention-auc',bad,reject=True)
    preload=load('evaluate_preload')
    control=[('alpha','beta'),('delta',)]
    for warm in (control,control[::-1],[('beta','alpha'),('delta',)],control[:1]):
        for flags in ([],[False],[True],[False,True],[False,False],[True,True],[True,True,True]):
            evidence=dict(control=control,warmed=warm,consumed=flags)
            expected=dict(compared_cases=preload['_compared_cases'](control,warm,flags),
                          selections_match=preload['_selections_match'](control,warm,flags))
            assert read(db,'preload-check',json.dumps(evidence))==[expected]
    # Generate a real benchmark report; no model, external data or live configuration.
    env=dict(PATH='',HOME=home,HERMES_HOME=home,CORTEX_HOME=home,TMPDIR=home,
             CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0',CORTEX_MODEL_DIR=home+'/none',CORTEX_PYDEPS=home+'/none')
    def run():
        p=subprocess.run([sys.executable,'-B',scripts/'benchmark_recall.py','--size','20','--repetitions','20'],
                         cwd=home,env=env,capture_output=True,text=True,timeout=60)
        assert p.returncode in (0,1) and p.stdout,p.stderr[-500:]
        result=json.loads(p.stdout)
        for row in result['conditions'].values():
            row.pop('stages',None)
        return result
    baseline=run()
    compare=load('compare_retrieval_reports')['compare_reports']
    checks=0
    for candidate in (baseline,run()):
        for tol in (0,20,50):
            expected=compare(baseline,candidate,max_latency_regression_percent=tol)
            got,=read(db,'compare-reports',json.dumps([baseline,candidate,tol]))
            assert got==expected,(got,expected)
            checks+=1
    for field,value in [('seed',-1),('repetitions',2),('p95_ms',-1),('p50_ms',True),('synthetic_hit_at_k',2)]:
        invalid=deepcopy(baseline)
        row=invalid if field in invalid else invalid['conditions']['raw']
        row[field]=value
        try:
            compare(baseline,invalid)
        except ValueError:
            read(db,'compare-reports',json.dumps([baseline,invalid,20]),reject=True)
        else:
            raise AssertionError(field)
    # A non-object must not silently remove the selection comparison.
    invalid=deepcopy(baseline)
    invalid['correctness']['preloaded_selection_matches_uncached']=[]
    read(db,'compare-reports',json.dumps([baseline,invalid,20]),reject=True)
    assert before==s._conn.serialize()
    s.close()
    print('41 AUC pairs on both probes, 28 preload selection controls,',checks,'comparisons on two synthetic runs; five invalid reports refused')
