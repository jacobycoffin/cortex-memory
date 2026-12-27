"""Pinned CortexHarnessAdapter before_turn and RecallBatch.finish against native CLI."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    from _cortex_bench_src import harness
    db = Path(home)/'native.db'
    native = Store(db)
    db.chmod(0o600)
    c = native._conn
    env = dict(HOME=home,PATH='',CORTEX_BLOOD_WRITES='yes',CORTEX_BLOOD_CHANNEL='blue',CORTEX_BLOOD_SESSION='test')
    def call(*args,fail=False,**changes):
        p = subprocess.run([ROOT/'cortex-bin',*args],env={**env,**changes},capture_output=True,timeout=10)
        assert p.returncode==int(fail) and not p.stderr,(args,p.returncode,p.stderr)
        if fail:
            assert not p.stdout
            return
        return json.loads(p.stdout)
    oracle = harness.CortexHarnessAdapter(Path(home)/'reference.db',token_budget=120)
    ref = oracle.memory.store._conn
    text = 'The cedar workshop uses a violet lantern.'
    def batch(op,arg,**kw):
        return call('--batch',db,op,arg,'120',**kw)
    for fresh in (True,False):
        a,created = oracle.remember(text)
        b,got = batch('remember',text)
        assert fresh==created==got
    q='cedar workshop'
    turn=oracle.before_turn(q,session_id='test')
    reply=batch('begin',q)
    assert reply['context'].replace(b[:8],a[:8])==turn.context
    assert reply['rendered']==[b]
    assert batch('finish',json.dumps(dict(task_id=reply['task_id'],used=[b],outcome='helpful')))==[b]
    assert turn.finish([a],outcome='helpful')==[a]
    def snapshot(con,uid):
        for table in ('memories','memory_versions','memory_presentations','memory_write_decisions',
                      'memory_context_terms','memory_fts','memory_recall_memberships','usage_records',
                      'memory_experience_events','access_log','memory_context_outcomes','recall_budget_observations'):
            rows=[]
            for row in con.execute('select * from '+table+' order by rowid'):
                obj=dict(row)
                if table=='access_log' and con is c:
                    assert obj['blood_channel']=='blue' and obj['session_id']=='test'
                    if obj['event']=='helpful': obj['session_id']=None  # approved audience retention
                for key in list(obj):
                    if key.endswith('_at') or key in ('system_from','decision_id','recall_set_id','task_id','event_id','usage_id','evidence_key','blood_channel'):
                        del obj[key]
                    elif key=='score' and obj[key] is not None: obj[key]=round(obj[key],5)
                    elif key.endswith('_json'): obj[key]=json.loads(obj[key])
                    elif obj[key]==uid: obj[key]='<memory>'
                rows.append(obj)
            yield table,rows
    for x,y in zip(snapshot(ref,a),snapshot(c,b),strict=True):
        assert x==y,(x,y)
    def ledger(con,uid):
        task,=con.execute('select task_id from usage_records').fetchone()
        for table in ('recall_runs','memory_traces','memory_trace_events','metacognitive_predictions'):
            for row in con.execute('select * from '+table+' order by rowid'):
                obj=dict(row)
                assert obj['task_id']==task
                for k,v in list(obj.items()):
                    if k in ('task_id','prediction_id','recall_id','trace_id','event_id','created_at','updated_at','completed_at','resolved_at','prepare_ms','stage_ms_json'):
                        del obj[k]
                    elif k.endswith('_json'):
                        obj[k]=json.loads(v.replace(uid,'<memory>'))
                    elif v==uid: obj[k]='<memory>'
                if table=='memory_traces':
                    item,=obj.pop('candidate_memories_json')
                    obj['candidate']=[item[k] for k in ('memory_id','kind','estimated_tokens','selected','reason')]+[round(item['score'],5),round(item['components']['semantic'],5)]
                yield table,obj
    for (t,x),(u,y) in zip(ledger(ref,a),ledger(c,b),strict=True):
        assert t==u
        if t=='recall_runs': x['query']='[redacted]'
        if t=='memory_traces': x.update(goal='[redacted]',queries_json=[])
        if t=='memory_trace_events' and x['event_type']=='retrieval_decision':
            x['payload_json'].update(goal='[redacted]',queries=[])
        assert x==y,(t,x,y)
    for override in [dict(CORTEX_BLOOD_CHANNEL='red'),dict(CORTEX_BLOOD_SESSION='other')]:
        assert not batch('begin',q,**override)['rendered']
    batch('remember',text,fail=True,CORTEX_BLOOD_WRITES='no')
    sample='sk'+'-'+'x'*32
    batch('remember',text+' '+sample,fail=True)
    assert c.execute('select count from secret_refusals').fetchone()[0]==1
    c.executescript("CREATE TRIGGER late BEFORE INSERT ON memory_write_decisions BEGIN SELECT RAISE(ABORT,'late'); END;")
    batch('remember','The garden workshop uses copper hinges.',fail=True)
    assert c.execute('select count(*) from memories').fetchone()[0]==1
    assert c.execute('select count(*) from blood_turn_origin').fetchone()[0]==1
    print('harness remember, duplicate, context, helpful, write and outcome records, launch isolation, refusal and rollback passed')
