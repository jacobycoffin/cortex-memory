"""Cold end-to-end top-one comparison, not a claim of equivalent algorithms."""
import hashlib, json, os, sqlite3, statistics, subprocess, sys, tempfile, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tests/parity'))
from schema import isolate, _cortex_modules

model=os.environ['CORTEX_BLOOD_MODEL']
indexed=os.environ.get('CORTEX_BENCH_INDEXED')=='yes'
if len(sys.argv)>1:
    db,query=sys.argv[1:]
    # Pin checked once by the parent, outside the timed region.
    Store,Retriever=_cortex_modules()
    s=Store(Path(db))
    search=Retriever(s,semantic_weight=0.25,semantic_pool=20,semantic_floor=0.60)
    search.density_budget_enabled=False
    hits=search.search(query,limit=1,token_budget=900,graph_depth=1)
    print(json.dumps(dict(id=hits[0].memory['id'] if hits else None,
        graph=any(h.components.get('graph',0)>0 for h in hits),
        bge=any(h.components.get('semantic_fusion',0)>0 for h in hits))))
    s.close()
    raise SystemExit

docs=['My automobile requires gasoline.', 'The violet lantern is in a shed.',
      'Copper bells hang in the eastern workshop.', 'The orchard contains pear trees.',
      'The library uses a maple desk.', 'A blue umbrella is in the hallway.']
queries=[('car needs fuel',0),('violet lantern',1),('eastern workshop',2),('pear trees',3),
         ('library desk',4),('blue umbrella',5),('lunar basalt deposits',None),('quantum hedgehogs',None)]
exe=ROOT/'cortex-bin'
with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    Store=isolate(tmp)
    os.environ['CORTEX_MODEL_DIR']=model
    from _cortex_bench_src.embeddings import get_embedder
    encoder=get_embedder(model)
    store=Store(home/'seed.db')
    ids=[]
    for text in docs:
        uid=store.add_memory(text,source_type='benchmark',source_category='TOOL_VERIFIED',
                              approval_state='operator_approved',storage_policy='explicit')[0]
        ids.append(uid)
        vec=encoder.embed_one(text)
        assert len(vec)==384
        store.set_memory_embedding(uid,encoder.model_id,vec)
    for a,b in [(0,5),(1,2),(3,4)]:
        assert store.add_edge(ids[a],ids[b],'related',evidence_type='manual',explanation='Synthetic pair')
    assert store.count_memory_embeddings(encoder.model_id)==len(ids)
    env=dict(HOME=tmp,HERMES_HOME=tmp,CORTEX_HOME=tmp,CORTEX_SRC=os.environ['CORTEX_SRC'],
             CORTEX_LIVE_DISCOVERY='0',CORTEX_PYDEPS=tmp+'/missing',CORTEX_MODEL_DIR=model,
             CORTEX_BLOOD_MODEL=model,CORTEX_ORT_LIB=os.environ['CORTEX_ORT_LIB'],PATH='',OPENBLAS_NUM_THREADS='1')
    runs=[]
    for n,arm in enumerate(('python','blood','blood','python')):
        report=dict(arm=arm,answers=[],ms=[],peak_kib=[],graph=0,bge=0)
        for i,(query,label) in enumerate(queries):
            db=home/f'{n}-{i}.db'
            dest=sqlite3.connect(db);store._conn.backup(dest);dest.close();db.chmod(0o600)
            cmd=[sys.executable,'-B',__file__,db,query] if arm=='python' else ([exe,'--model-rank',db,query] if indexed else [exe,'--recall-lab',db,'bge-graph',query])
            t=time.perf_counter()
            out=subprocess.check_output(['/usr/bin/time','-o',home/'rss','-f','%M',*cmd],env=env,timeout=45)
            report['ms'].append(round(1000*(time.perf_counter()-t),3))
            result=json.loads(out)
            report['peak_kib'].append(int((home/'rss').read_text()))
            report['answers'].append(ids.index(result['id']) if result['id'] else None)
            if arm=='blood' and indexed:
                assert result['vectors']==len(ids)
                report['bge']+=int(result['semantic'])
            if arm=='python':
                for key in ('graph','bge'): report[key]+=int(result[key])
        if arm=='python': assert report['graph'] and report['bge'],report
        elif indexed:
            assert report['bge']
            del report['graph']
        else:
            del report['graph'], report['bge']
        runs.append(report)
    store.close()
    labels=[idx for _,idx in queries]
    summary={}
    for a,b in ((0,3),(1,2)):
        x,y=runs[a],runs[b]
        assert x['answers']==y['answers']
        summary[x['arm']]=dict(median_ms=statistics.median(x['ms']+y['ms']),
            peak_kib=max(x['peak_kib']+y['peak_kib']),correct=sum(i==j for i,j in zip(labels,x['answers'],strict=True)))
    diff=[i for i,(a,b) in enumerate(zip(runs[0]['answers'],runs[1]['answers'],strict=True)) if a!=b]
    print(json.dumps(dict(mode='indexed' if indexed else 'lab',sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),labels=labels,
                          differing_indices=diff,summary=summary,runs=runs),indent=2))
