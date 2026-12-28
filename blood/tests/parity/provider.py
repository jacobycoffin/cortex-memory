"""Use only a private synthetic v34 store and the pinned offline provider."""
import json, os, subprocess, sys
from reader import ROOT, Path, isolate, tempfile


def offline(event, args):
    if event in ('socket.connect','socket.getaddrinfo','socket.sendto'):
        raise AssertionError('network attempted')


sys.addaudithook(offline)
with tempfile.TemporaryDirectory() as tmp:
    src=os.environ['CORTEX_SRC']
    os.environ.clear()
    os.environ.update(CORTEX_SRC=src,PATH=os.defpath,TMPDIR=tmp)
    Store=isolate(tmp)
    import _cortex_bench_src as ref
    from _cortex_bench_src import cognition, attribution, metacognition, hermes_receipts
    class Registry:
        def __init__(self):
            self.providers={}
        def register_memory_provider(self,p):
            self.providers[p.name]=p
        def register_hook(self,name,fn):
            assert name=='transform_llm_output' and callable(fn)
    ctx=Registry()
    ref.register(ctx)
    assert list(ctx.providers)==['cortex']
    provider=ctx.providers['cortex']
    db=Path(tmp)/'fixture.db'
    provider._explicit_config.update(db_path=str(db),background_preload=False,semantic_fusion_weight=0,
                                     warm_embeddings=False,cross_session_continuity=False,memory_receipts=False)
    provider.initialize('fixture',hermes_home=tmp)
    store=provider._store
    db.chmod(0o600)
    c=store._conn
    assert Path(c.execute('pragma database_list').fetchone()[2])==db
    provider._retriever.density_budget_enabled=False
    binary=ROOT/'cortex-bin'
    env={'HOME':tmp,'PATH':'','CORTEX_BLOOD_RECEIPTS':'yes','CORTEX_BLOOD_WRITES':'yes'}
    for name in ['other','Cortex','']:
        assert name not in ctx.providers
        assert subprocess.run([binary,'--provider',name,db,'hello'],env=env).returncode==1
    def insert(text,approval='operator_approved',scope=None):
        return store.add_memory(text,source_type='benchmark',source_category='TOOL_VERIFIED',
                                approval_state=approval,scope=scope,storage_policy='explicit')[0]
    ids=[insert('The cedar workshop uses a violet lantern.')]
    log=Path(tmp)/'network.trace'
    if sys.platform=='darwin':
        # macOS has no strace. Enforce isolation rather than claiming a trace.
        guard=['/usr/bin/sandbox-exec','-p','(version 1)(allow default)(deny network*)']
    else:
        guard=['/usr/bin/strace','-qq','-f','-e','trace=network','-o',log]
    p=subprocess.Popen([*guard,binary,'--mcp','--provider','cortex',db],
                       stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,env=env)
    def rpc(method,**params):
        p.stdin.write(json.dumps(dict(jsonrpc='2.0',method=method,id=1,params=params))+'\n')
        p.stdin.flush()
        return json.loads(p.stdout.readline())
    def tool(name,query,**kw):
        return rpc('tools/call',name=name,arguments=dict(query=query,**kw))['result']
    def search(query):
        response=tool('memory_search',query)
        assert not response['isError'],response
        return response['structuredContent']
    try:
        assert 'error' in rpc('tools/call',name='memory_search',arguments={'query':'hello'})
        assert 'result' in rpc('initialize')
        tools = rpc('tools/list')['result']['tools']
        assert {t['name'] for t in tools}=={'memory_search','memory_preview','memory_feedback','memory_prefetch','memory_stage'}
        feedback_tool = next(t for t in tools if t['name']=='memory_feedback')
        assert {'successful','confirmed','validated'} <= set(feedback_tool['inputSchema']['properties']['outcome']['enum'])
        assert not tool('memory_preview','I want to run this today')['structuredContent']['preview']
        for query in ('hello','cedar workshop','my lantern','what is the lantern?','absentquartz'):
            provider.queue_prefetch(query,session_id='fixture')
            mark=c.execute('pragma data_version').fetchone()[0]
            assert not tool('memory_prefetch',query)['isError']
            assert c.execute('pragma data_version').fetchone()[0]==mark
            plan=cognition.plan_recall(query)
            hits=provider._retriever.search(query,limit=plan.limit,token_budget=plan.token_budget,graph_depth=0) if plan.needs_memory else []
            cli=json.loads(subprocess.check_output([binary,'--provider',provider.name,db,query],env=env))
            native=search(query)
            assert native['plan']==plan.as_dict()
            assert native['receipt']==attribution.format_memory_receipt([x.memory['id'] for x in hits])
            assert cli['receipt']=='' and native['evidence']==cli['evidence']
            assert [x['id'] for x in native['rows']]==[x.memory['id'] for x in hits]
            assert native['shadow']==cli['shadow']==[metacognition.assess_retrieval(h).as_record() for h in hits]
        note='The pavilion contains a brass astrolabe.'
        secret='sk-'+'q'*32
        rejected=rpc('tools/call',name='memory_stage',arguments={'query':note+' '+secret})
        assert rejected['id'] is None and rejected['result']['isError'] and note not in str(rejected) and secret not in str(rejected)
        assert tool('memory_stage',note,scope={'namespace':'amber'})['isError']
        assert not c.execute('select * from memory_creation_proposals').fetchall()
        assert tool('memory_stage',note)['structuredContent']=={'status':'pending','recallable':False}
        assert not search('astrolabe')['rows']
        pid=c.execute('select proposal_id from memory_creation_proposals').fetchone()[0]
        for action in ('remember','undo'):
            subprocess.check_call([binary,'--write-db',db,'review',pid,action],env=env,stdout=subprocess.DEVNULL)
            assert bool(search('astrolabe')['rows'])==(action=='remember')
        for word in ('blueprints','stone','pine','river'):
            ids.append(insert(f'The cedar workshop stores {word} near the window.'))
        hidden=[insert('The cedar workshop has an unapproved map.','unreviewed'),
                insert('The cedar workshop has a hidden map.',scope={'namespace':'amber'})]
        query='cedar workshop'
        response=search(query)
        order=[x['id'] for x in response['rows']]
        assert len(order)>3 and set(order)<=set(ids),order
        assert response['receipt']==attribution.format_memory_receipt(order)
        assert len(response['receipt'].splitlines()) == 1
        assert response['receipt'].count('M:') == 3
        assert not any(x in json.dumps(response) for x in hidden)
        def stats():
            return dict((row[0],tuple(row[1:])) for row in c.execute('select id,used_count,success_count,confirmed_count,validated_count,helpful_count,harmful_count,false_positive_count,retrieved_count,confidence from memories'))
        oracle=Store(Path(tmp)/'feedback.db')
        target=oracle.add_memory('The cedar workshop uses a violet lantern.',storage_policy='explicit')[0]
        def grade(text,outcome=''):
            return not tool('memory_feedback',text,outcome=outcome)['isError']
        assert not grade('M:'+order[-1][:8]+' wrong')
        assert not grade('M:'+order[0][:8]+' maybe wrong?')
        for event in ('used','successful','confirmed','validated','ignored','helpful','wrong','irrelevant','retrieved'):
            first=search(query)['rows'][0]['id']
            for conn, mid in ((c, first), (oracle._conn, target)):
                with conn:
                    conn.execute("INSERT INTO reconsolidation_events(event_id,memory_id,corrected_at) VALUES(?,?,'2001-01-01')", (event,mid))
            text='M:'+first[:8]+' '+event
            before=stats()
            natural=event in ('wrong','irrelevant')
            if natural: assert hermes_receipts._receipt_feedback_outcome(text,[first])==(event,[first])
            assert grade(text,'' if natural else event),event
            assert not grade(text,event)
            after=stats()
            assert all(after[k]==before[k] for k in before if k!=first)
            sql='select used_count,success_count,confirmed_count,validated_count,helpful_count,harmful_count,false_positive_count,retrieved_count,confidence from memories'
            prev=oracle._conn.execute(sql).fetchone()
            oracle.log_access(target,event)
            reuse = "SELECT status,first_reused_at IS NOT NULL FROM reconsolidation_events WHERE event_id=?"
            assert tuple(c.execute(reuse,(event,)).fetchone()) == tuple(oracle._conn.execute(reuse,(event,)).fetchone())
            new=oracle._conn.execute(sql).fetchone()
            assert [a-b for a,b in zip(after[first],before[first])]==[a-b for a,b in zip(new,prev)],event
        oracle.close()
        first=search(query)['rows'][0]['id']
        c.execute("update memory_recall_memberships set revoked_at=datetime('now') where memory_id=?",(first,))
        c.commit()
        assert not grade('M:'+first[:8]+' wrong')
        assert first not in json.dumps(search(query))
        assert rpc('shutdown')['result'] is None
        assert 'error' in rpc('tools/call',name='memory_search',arguments={'query':'hello'})
    finally:
        p.stdin.close()
        assert p.wait(timeout=10)==0
        provider.shutdown()
    if sys.platform!='darwin': assert not log.read_text().strip(),log.read_text()
    print('registry, lifecycle, CLI/MCP vs core plan, ordered IDs, assessments, isolation, receipts, nine access deltas, reuse, revocation and network isolation passed')
