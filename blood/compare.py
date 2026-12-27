"""Interleave fresh processes; queries are scored outside each engine."""
import json, os, statistics, subprocess, sys, tempfile, time, hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parent
fixture=ROOT/('fresh.json' if os.getenv('FRESH')=='1' else 'fixture.json')

def blood(folder,docs,queries,model):
    from engine import execute
    log=folder/'events'
    start=time.perf_counter()
    for i,text in enumerate(docs):execute(log,'remember','lab',str(i),text)
    write_ms=1000*(time.perf_counter()-start);times=[];rows=[]
    for q in queries:
        start=time.perf_counter()
        out=execute(log,'search','lab','-',q,model)
        times.append(1000*(time.perf_counter()-start))
        rows.append([line.split('\t')[-1] for line in out if line!='MISS'])
    return dict(query_ms=times,write_ms=write_ms,results=rows)

def arm(name):
    doc=json.loads(fixture.read_text());docs=doc['documents'];queries=[x['query'] for x in doc['queries']]
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        if name=='python':
            import python_arm
            r=python_arm.run(folder,docs,queries)
        else:r=blood(folder,docs,queries,os.environ['CORTEX_BLOOD_MODEL'] if name=='hybrid' else None)
        assert len(r['results'])==len(queries)==len(r['query_ms'])
        ids=[[docs.index(t) for t in hits] for hits in r['results']]
        print(json.dumps(dict(ids=ids,write_ms=r['write_ms'],query_ms=r['query_ms'])))

def compare():
    f=json.loads(fixture.read_text());questions=f['queries'];assert len(set(f['documents']))==len(f['documents'])
    names=['python','blood','hybrid'];runs={k:[] for k in names}
    for order in (names,names[::-1],names,names[::-1]):
        for name in order:
            with tempfile.TemporaryDirectory() as t:
                env={k:os.environ[k] for k in ('PATH','CORTEX_SRC','CORTEX_BLOOD_MODEL')}
                env.update(FRESH=os.getenv("FRESH","0"),HOME=t,HERMES_HOME=t,CORTEX_HOME=t,CORTEX_DB=t+'/test.db',CORTEX_LIVE_DISCOVERY=t+'/disabled',TMPDIR=t,HF_HUB_OFFLINE='1',PYTHONDONTWRITEBYTECODE='1',OPENBLAS_NUM_THREADS='1')
                data=subprocess.check_output([sys.executable,'-B',__file__,name],cwd=t,env=env,timeout=120)
                run=json.loads(data.splitlines()[-1]);runs[name].append(run)
    summary={}
    for k,items in runs.items():
        hits=[]
        for item in items:
            h={}
            for kind in ('direct','paraphrase','absent'):
                pairs=[(x['expected'],a) for x,a in zip(questions,item['ids']) if x['kind']==kind]
                h[kind]=dict(n=len(pairs),top1=sum(e in a[:1] for e,a in pairs),top5=sum(e in a[:5] for e,a in pairs)) if kind!='absent' else dict(n=len(pairs),abstained=sum(not a for _,a in pairs))
            hits.append(h)
        med=statistics.median
        summary[k]=dict(write_ms=round(med(i['write_ms'] for i in items),2),first_ms=round(med(i['query_ms'][0] for i in items),2),warm_ms=round(med(v for i in items for v in i['query_ms'][1:]),2),quality=hits[0],consistent=all(h==hits[0] for h in hits))
    print(json.dumps(dict(summary=summary,fixture_sha=hashlib.sha256(fixture.read_bytes()).hexdigest(),runs=runs),indent=2))
if __name__=='__main__':
    if len(sys.argv)>1:arm(sys.argv[1])
    else:compare()
