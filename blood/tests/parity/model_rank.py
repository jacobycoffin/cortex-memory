"""Differential preindexed BGE and graph queries in model_graph.py."""
import ast,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tests/parity'))
from schema import isolate,_cortex_modules
source=ast.parse(ROOT.joinpath('docs/parity/model_graph.py').read_text())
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
    engine=Retriever(store,semantic_weight=.25,semantic_pool=20,semantic_floor=.60)
    engine.density_budget_enabled=False
    c=store._conn
    sys.path.insert(0,str(ROOT))
    from hermes_bridge import BloodProvider
    try:
        BloodProvider(str(exe),str(db),channel="private",model_dir=model,ort_lib="relative")
        raise AssertionError("relative library path accepted")
    except ValueError:
        pass
    provider=BloodProvider(str(exe),str(db),channel="private",model_dir=model,ort_lib=env["CORTEX_ORT_LIB"])
    try:
        provider.initialize("semantic-smoke")
        result=json.loads(provider.handle_tool_call("cortex_memory",dict(action="search",query="car needs fuel")))
        assert docs[0] in result["evidence"],result
    finally:
        provider.shutdown()
    # Native local backfill uses the pinned model and leaves existing rows intact.
    import sqlite3, struct
    fill = home/'fill.db'
    with sqlite3.connect(fill) as copy:
        c.backup(copy)
        fill.chmod(0o600)
        copy.execute('delete from memory_embeddings where memory_id=?', (ids[0],))
        copy.commit()
        def backfill():
            result = subprocess.run([exe,'--backfill-vectors',fill,'8'], env=env,
                                    capture_output=True, timeout=30, check=True)
            return json.loads(result.stdout)
        assert backfill()=={'examined':1,'embedded':1}
        actual = copy.execute('select vector from memory_embeddings where memory_id=?',(ids[0],)).fetchone()[0]
        expected = c.execute('select vector from memory_embeddings where memory_id=?',(ids[0],)).fetchone()[0]
        assert max(abs(a-b) for a,b in zip(struct.unpack('<384f',actual),struct.unpack('<384f',expected))) < 1e-4
        assert backfill()=={'examined':0,'embedded':0}
    copy.close()
    (home/'models').mkdir()
    (home/'models'/'bge-small-en-v1.5').symlink_to(Path(model).resolve(),target_is_directory=True)
    del env['CORTEX_BLOOD_MODEL']
    trace_ids=set()
    def check_trace(q,audit,n):
        assert len(bytes.fromhex(audit['trace_id']))==16 and audit['trace_id'] not in trace_ids
        trace_ids.add(audit['trace_id'])
        _,diag=engine.search_detailed(q,limit=n,token_budget=900,graph_depth=1)
        def signature(row):return row['reason'],round(row['score'],5)
        actual=sorted(map(signature,audit['candidates']))
        want=sorted(map(signature,diag.candidate_decisions))
        assert actual==want,(q,n,actual,want)
    def run(q):
        p=subprocess.run([exe,'--model-rank',db,q],env=dict(env,CORTEX_BLOOD_TRACE='stderr'),capture_output=True,check=True,text=True,timeout=20)
        result=json.loads(p.stdout)
        audit=json.loads(p.stderr)
        assert q not in p.stderr and not any(uid in p.stderr for uid in ids)
        check_trace(q,audit,1)
        hits=engine.search(q,limit=1,token_budget=900,graph_depth=1)
        idx=ids.index(result['id']) if result['id'] else None
        target=ids.index(hits[0].memory['id']) if hits else None
        assert idx==target and result['vectors']==len(ids),(q,idx,target)
        assert result['semantic']==bool(hits and hits[0].components.get('semantic_fusion'))
        if hits:assert abs(result['score']-hits[0].score)<2e-6,(q,result,hits[0].score)
        else:assert result['score'] is None
        if hits:
            chosen,=[s for s in audit['candidates'] if s['decision']=='selected']
            for field,key in [('fusion','semantic_fusion'),('lift','semantic_lift'),('graph','graph')]:
                assert abs(chosen['components'][field]-hits[0].components.get(key,0))<2e-6,(field,q)
        return result
    answers=[run(q) for q,_ in fixture['queries']]
    assert answers[0]['semantic'] and answers[0]['id']==ids[0]
    assert answers[7]['id']==ids[1] and not answers[7]['semantic'] # shared false positive
    # A single stdio process, explicitly indexed by the launcher, with no model
    # override and no executable search path. Never inherit a profile or live DB.
    indexed=dict(env,CORTEX_BLOOD_DB=str(db),CORTEX_BLOOD_TRACE='stderr',CORTEX_BLOOD_INDEXED='yes')
    indexed.pop('CORTEX_MODEL_DIR')
    server=subprocess.Popen([exe,'--mcp'],env=indexed,text=True,stdin=-1,stdout=-1,stderr=-1)
    def rpc(method,**params):
        server.stdin.write(json.dumps(dict(jsonrpc='2.0',method=method,id=1,params=params))+'\n')
        server.stdin.flush()
        return json.loads(server.stdout.readline())['result']
    assert rpc('initialize')['serverInfo']['name']=='cortex'
    def search(q,n=1,brief=False):
        result=rpc('tools/call',name='context_brief' if brief else 'memory_search',
                   arguments=dict(task=q) if brief else dict(query=q,limit=n))
        assert not result['isError'],result
        line=server.stderr.readline()
        assert not any(uid in line for uid in ids) and q not in line
        trace=json.loads(line)
        assert trace['surface']==('brief' if brief else 'mcp')
        check_trace(q,trace,6 if brief else n)
        text=result['content'][0]['text']
        return (text if brief else json.loads(text)['results']),trace['candidates']
    for n in (1,6):
        for q,_ in fixture['queries']:
            got,audit=search(q,n)
            wanted=engine.search(q,limit=n,token_budget=900,graph_depth=1)
            assert [h['id'] for h in got]==[h.memory['id'] for h in wanted],(q,n,[ids.index(h['id']) for h in got],[ids.index(h.memory['id']) for h in wanted])
            for hit,row in zip(wanted,got): assert abs(hit.score-row['score'])<0.000051
    text,audit=search('car needs fuel',brief=True)
    assert docs[0] in text and any(h['rendered'] and h['components']['fusion']>0 for h in audit)
    plain=Retriever(store,semantic_weight=0,semantic_model_id=None)
    plain.density_budget_enabled=False
    def graph_cli():
        p=subprocess.run([exe,'--db',db,'search','violet lantern'],env=dict(env,CORTEX_BLOOD_TRACE='stderr'),text=True,capture_output=True,check=True,timeout=10)
        assert ids[2] not in p.stderr
        return json.loads(p.stdout),json.loads(p.stderr)['candidates']
    got,trace=graph_cli()
    wanted=plain.search('violet lantern',limit=6,token_budget=700,graph_depth=1)
    assert [h['id'] for h in got]==[h.memory['id'] for h in wanted]==[ids[1],ids[2]]
    for h,ref in zip(got,wanted):
        assert abs(h['score']-ref.score)<1e-5
        for k,v in ref.as_dict()['components'].items(): assert abs(v-h['components'][k])<0.000011,(k,v,h['components'][k])
    c.execute("update memories set scope_json=json_object('channel','other') where id=?",(ids[2],));c.commit()
    got,trace=graph_cli()
    assert [h['id'] for h in got]==[ids[1]] and len(trace)==1
    c.execute("update memories set scope_json='{}' where id=?",(ids[2],));c.commit()
    def verify_excluded():
        c.commit()
        p=subprocess.run([exe,'--model-rank',db,'car needs fuel'],env=dict(env,CORTEX_BLOOD_TRACE='stderr'),text=True,capture_output=True,check=True,timeout=30)
        obj=json.loads(p.stdout)
        assert obj['vectors']==5 and obj['id']!=ids[0]
        assert ids[0] not in p.stderr and 'fuel' not in p.stderr and json.loads(p.stderr)['surface']=='model'
    c.execute('update memory_recall_memberships set revoked_at=created_at where memory_id=?',(ids[0],));verify_excluded()
    got,_=search('car needs fuel',6)
    assert ids[0] not in [h['id'] for h in got]
    server.stdin.close()
    assert server.wait(timeout=10)==0 and not server.stderr.read()
    c.execute('update memory_recall_memberships set revoked_at=NULL where memory_id=?',(ids[0],))
    c.execute("update memories set scope_json=json_object('channel','other') where id=?",(ids[0],));verify_excluded()
    c.execute("update memories set scope_json='{}' where id=?",(ids[0],))
    c.execute('update memory_embeddings set vector=zeroblob(1) where memory_id=?',(ids[0],));verify_excluded()
    store.close()
    print('Indexed BGE: CLI top one, persistent MCP limits 1/6 and brief, graph-only neighbor, scope, revocation and malformed vector passed')
