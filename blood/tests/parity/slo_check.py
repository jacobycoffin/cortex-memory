"""Frozen JSON budget projections, not measurements or generated benchmark data."""
from reader import ROOT, Path, tempfile, subprocess, json
import os,sys

with tempfile.TemporaryDirectory() as tmp:
    path=Path(tmp)/'report.json';limits=Path(tmp)/'budget.json'
    env=dict(HOME=tmp,HERMES_HOME=tmp,PATH='')
    script=Path(os.environ['CORTEX_SRC'])/'scripts/slo_check.py'
    def native(payload):
        return subprocess.run([ROOT/'cortex-bin','--slo-check'],input=payload,env=env,capture_output=True,text=True,timeout=8)
    count=0
    for size in [0,1,2,3,5,10,15,21,30,50]:
        rows=[dict(retrieval_latency_ms=i*23.5,returned_memories=['private'] if i%7 else []) for i in range(size)]
        report=dict(cases=rows);path.write_text(json.dumps(report))
        for budget in [{},dict(retrieval_p95_ms=1.0,zero_result_share=1.0),dict(retrieval_max_ms=2.0)]:
            limits.write_text(json.dumps(budget))
            ref=subprocess.run([sys.executable,'-B',script,'--report',path,'--budget',limits,'--json'],env=env,capture_output=True,text=True,timeout=8)
            got=native(json.dumps(dict(report,budget=budget)))
            assert got.returncode==ref.returncode in (0,1),(size,got,ref)
            assert json.loads(got.stdout)==json.loads(ref.stdout),(size,got.stdout,ref.stdout)
            assert not got.stderr and 'private' not in got.stdout
            count+=1
    # Recheck the real recorded cold indexed timings separately from boundary fixtures.
    measured=json.loads((ROOT/'docs/parity/indexed_graph.json').read_text())
    for arm in measured['runs']:
        rows=[dict(retrieval_latency_ms=ms,returned_memories=[] if answer is None else [answer]) for ms,answer in zip(arm['ms'],arm['answers'],strict=True)]
        path.write_text(json.dumps(dict(cases=rows)))
        wanted=subprocess.run([sys.executable,'-B',script,'--report',path,'--json'],env=env,capture_output=True,text=True,timeout=8)
        got=native(path.read_text())
        assert got.returncode==wanted.returncode and got.returncode in (0,1)
        a,b=map(json.loads,[got.stdout,wanted.stdout])
        import math
        observed=a.pop('observed');reference=b.pop('observed')
        assert a==b and observed.keys()==reference.keys()
        assert all(math.isclose(observed[k],v,abs_tol=1e-10) for k,v in reference.items())
    for bad in ['{"cases":[null]}','{}' ,'{','{"cases":null}','{"cases":[],"cases":[]}','{"cases":[],"budget":{"bogus":1}}']:
        p=native(bad);assert p.returncode==2 and not p.stdout
    print(count,'paired SLO payloads, budgets, empty results, exits and malformed refusals passed')
