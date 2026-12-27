"""Untimed ablation of the false positive in model_graph.py."""
import ast,hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tests/parity'))
from schema import isolate,_cortex_modules
source=ast.parse(Path(__file__).with_name('model_graph.py').read_text())
fixture={n.targets[0].id:ast.literal_eval(n.value) for n in source.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('docs','queries')}
docs=fixture['docs'];query,label=fixture['queries'][7]
assert label is None
model=os.environ['CORTEX_BLOOD_MODEL']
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
    store._conn.commit()
    db=home/'seed.db';db.chmod(0o600)
    _,Retriever=_cortex_modules()
    results={}
    for op,args in [('rank',['--read-db',db,'rank',query]),('direct',['--db',db,'search',query])]:
        hits=json.loads(subprocess.check_output([exe,*args],env=env,text=True,timeout=10))
        results[op]=[dict(index=ids.index(h['id']),score=h['score']) for h in hits]
    for depth in [0,1]:
        for weight in [0,.25]:
            engine=Retriever(store,semantic_weight=weight,semantic_pool=20,semantic_floor=.60)
            engine.density_budget_enabled=False
            hits=engine.search(query,limit=1,token_budget=900,graph_depth=depth)
            results[f'python_graph{depth}_weight{weight}']=[dict(index=ids.index(h.memory['id']),score=h.score,components={k:v for k,v in h.components.items() if k in ('semantic_fusion','semantic_vector_similarity','graph','semantic_lift','lexical')}) for h in hits]
        p=subprocess.run([exe,'--recall-lab',db,'bge-graph' if depth else 'bge',query],env=dict(env,CORTEX_BLOOD_TRACE='stderr'),text=True,capture_output=True,check=True,timeout=30)
        answer=json.loads(p.stdout);audit=json.loads(p.stderr)
        assert len(audit['candidates'])==len(docs)
        results[f'blood_graph{depth}']=dict(index=ids.index(answer['id']) if answer['id'] else None,reason=answer['trace']['reason'],signals=sorted(audit['candidates'],key=lambda x:-x['score'])[:2])
    store.close()
    assert results['python_graph1_weight0.25'][0]['index']==1
    assert results['blood_graph1']['index'] is None
    print(json.dumps(dict(binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),index=7,answers=results),indent=2))
