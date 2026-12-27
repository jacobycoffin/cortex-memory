"""Exercise both persistent servers on equivalent private, synthetic databases."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json
import sqlite3

with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    from _cortex_bench_src import mcp_server as ref
    service = ref.CortexService(Path(tmp),warm=False)
    db = Path(tmp)/'blood.db'
    store = Store(db)
    db.chmod(0o600)
    binary = ROOT/'cortex-bin'
    env = dict(PATH='',HOME=tmp,CORTEX_BLOOD_DB=str(db))
    def cli(*args):
        return json.loads(subprocess.check_output([binary,'--db',db,*args],env=env,timeout=10))
    def start(write):
        return subprocess.Popen([binary,'--mcp'],stdin=-1,stdout=-1,text=True,
            env=dict(env,CORTEX_BLOOD_WRITES='yes' if write else 'no'))
    def rpc(method,**params):
        p.stdin.write(json.dumps(dict(id=7,jsonrpc='2.0',method=method,params=params))+'\n')
        p.stdin.flush()
        return json.loads(p.stdout.readline())
    def call(name,**args):
        r=rpc('tools/call',name=name,arguments=args)['result']
        assert not r['isError'],name
        text=r['content'][0]['text']
        return text if name=='context_brief' else json.loads(text)
    def stop():
        p.stdin.close()
        assert p.wait(timeout=5)==0
    p=start(False)
    assert rpc('initialize')['result']['serverInfo']['name']=='cortex'
    assert rpc('tools/list')['result']['tools']==[t for t in ref.TOOLS if t['name'] not in ('remember','forget')]
    assert 'error' in rpc('tools/call',name='remember',arguments={'content':'Do not write.'})
    stop()
    p=start(True)
    assert rpc('initialize')['result']['capabilities']=={'tools':{'listChanged':False}}
    assert rpc('tools/list')['result']['tools']==ref.TOOLS
    assert call('context_brief')==service.brief()
    assert cli('stats')==store.stats()
    text='The cedar workshop uses a violet lantern.'
    for _ in range(2):
        a=service.remember(text)
        b=call('remember',content=text)
        assert {**a,'id':None}=={**b,'id':None},(a,b)
    x,y=a['id'],b['id']
    assert call('context_brief').replace(y[:8],x[:8])==service.brief()
    for query in ('violet lantern','chromium ziggurat'):
        got=call('memory_search',query=query)['results']
        want=service.search(query)
        keys=('content','kind','source','state')
        assert [[r[k] for k in keys] for r in got]==[[r[k] for k in keys] for r in want],(got,want)
        from _cortex_bench_src.retrieval import MemoryRetriever
        rich=cli('search',query)
        reference=[h.as_dict() for h in MemoryRetriever(store).search(query)]
        assert rich==reference,(rich,reference)
        assert [dict(id=h['id'],kind=h['kind'],content=h['content'],score=round(h['score'],4),
                     source=h['source_category'],state=h['state'],updated_at=store.get_memory(h['id'])['updated_at'])
                for h in rich]==got
    assert call('context_brief',task='violet lantern').replace(y[:8],x[:8])==service.brief('violet lantern')
    actual=call('stats'); expected=service.stats()
    assert actual=={k:expected[k] for k in actual},(actual,expected)
    assert call('forget',id=y[:8])=={**service.forget(x[:8]),'id':y}
    assert not call('memory_search',query='violet lantern')['results']
    assert store.get_memory(y)['state']=='archived'
    assert len(store.versions(y))==2
    sample='sk'+'-'+'x'*32
    for args in ({'content':text+' '+sample},{'content':text,'entities':[sample]}):
        result=rpc('tools/call',name='remember',arguments=args)
        assert result['id'] is None and result['result']['isError'] and sample not in str(result)
    assert store._conn.execute('select count from secret_refusals').fetchone()[0]==2
    assert cli('remember','The fictional mariner prefers silver bells.','--kind','preference','--pin')['created']
    assert '[pinned]' in call('context_brief')
    assert cli('stats')==store.stats()
    for local in (store,service.store):
        local.add_memory('The hidden cobalt workshop uses a violet lantern.',approval_state='operator_approved',
                         scope={'channel':'blue'},storage_policy='explicit')
    assert 'cobalt' in service.brief()
    assert 'cobalt' not in call('context_brief')
    print('scope difference: pinned MCP core includes channel-only body; native excludes it')
    assert 'cobalt' not in call('context_brief',task='violet lantern')
    assert not call('memory_search',query='cobalt workshop')['results']
    assert 'cobalt' not in call('context_brief',task='channel=blue',channel='blue')
    stop()
    for channel in ('amber','*','blue'):
        env['CORTEX_BLOOD_CHANNEL']=channel
        p=start(False)
        rpc('initialize')
        brief=call('context_brief',task='channel=blue',channel='blue')
        assert ('cobalt' in brief)==(channel=='blue'),channel
        assert 'silver bells' in brief
        if channel=='blue':
            for scope in ('{"channel":"blue","domain":"private"}',
                          '{"channel":"blue","channel":"amber"}', '{"channel":"amber"}'):
                store._conn.execute("update memories set scope_json=? where content like '%cobalt%'",(scope,))
                store._conn.commit()
                assert 'cobalt' not in call('context_brief')
        stop()
    del env['CORTEX_BLOOD_CHANNEL']
    p=start(True)
    rpc('initialize')
    # Same process, external commits: no statement may retain a prior snapshot.
    query = 'silver bells'
    def visible():
        return call('memory_search',query=query)['results']
    uid = visible()[0]['id']
    c = store._conn
    c.execute("update memories set scope_json=json_object('channel','blue') where id=?", (uid,))
    c.commit()
    assert not visible()
    c.execute("update memories set scope_json='{}' where id=?", (uid,))
    c.commit()
    assert visible()[0]['id'] == uid
    c.execute("update memory_recall_memberships set revoked_at='2026-01-01' where memory_id=?", (uid,))
    c.commit()
    assert not visible()
    def refused():
        assert rpc('tools/call',name='memory_search',arguments={'query':query})['result']['isError']
    c.execute("update meta set value='35' where key='schema_version'")
    c.commit()
    refused()
    c.execute("update meta set value='34' where key='schema_version'")
    c.commit()
    assert not visible()
    db.chmod(0o644)
    refused()
    db.chmod(0o600)
    assert not visible()
    # Force failure at the last write, after FTS, version and feature creation.
    body = 'The fictional telescope has a turquoise lens.'
    def reject_write():
        assert rpc('tools/call',name='remember',arguments={'content':body})['result']['isError']
    c.execute("create trigger reject_decision before insert on memory_write_decisions begin select raise(abort,'stop'); end")
    c.commit()
    before = list(c.iterdump())
    reject_write()
    assert list(c.iterdump()) == before
    c.execute('drop trigger reject_decision')
    c.commit()
    original_id = call('remember',content=body)['id']
    assert not call('remember',content=body)['created']
    c.execute("update memory_recall_memberships set revoked_at='2026-01-01' where memory_id=?", (original_id,))
    c.commit()
    assert not call('forget',id=original_id)['archived']
    c.execute('begin immediate')  # diagnostic response must release the writer
    c.execute("update meta set value='35' where key='schema_version'")
    c.commit()
    reject_write()
    c.execute("update meta set value='34' where key='schema_version'")
    c.commit()
    assert call('remember',content='The compass uses ivory markings.')['created']
    db.chmod(0o644)
    reject_write()
    db.chmod(0o600)
    assert not call('memory_search',query='turquoise lens')['results']
    stop()
    subprocess.run([binary,'--write-db',db,'stage','observatory','The observatory uses a brass astrolabe.'],env=env,check=True)
    assert cli('review','list')[0]['proposal_id']=='observatory'
    mid=cli('review','approve','observ')[0]['memory_id']
    assert cli('review')==[]
    with sqlite3.connect(db) as verify:
        assert verify.execute('select approval_state from memories where id=?',(mid,)).fetchone()==('operator_approved',)
    assert store.get_memory(mid)
    assert store.get_memory(mid)['approval_state']=='operator_approved'
    assert cli('review')==[]
    assert not list(store._conn.execute('pragma foreign_key_check'))
    store.close()
    service.store.close()
    # Replace the entire private directory, not a WAL database in isolation.
    original = Path(tmp)/'original'
    original.mkdir()
    db = original/'rotate.db'
    env['CORTEX_BLOOD_DB'] = str(db)
    def new_store(body):
        fresh = Store(db)
        fresh.add_memory(body,approval_state='operator_approved',storage_policy='explicit')
        fresh.close()
        db.chmod(0o600)
    new_store('The silver bells are inside the tower.')
    p = start(True)
    assert 'result' in rpc('initialize')
    assert 'tower' in visible()[0]['content']
    assert call('remember',content=body)['created']
    original.rename(Path(tmp)/'retired')
    original.mkdir()
    new_store('The silver bells are inside the garden.')
    assert call('remember',content=body)['created']
    assert call('memory_search',query='turquoise lens')['results'][0]['content']==body
    assert [r['content'] for r in visible()] == ['The silver bells are inside the garden.']
    stop()
    db = Path(tmp)/'blood.db'
    assert not any(sample.encode() in f.read_bytes() for f in db.parent.glob('blood.db*'))
    print('5 exact tool schemas, 3 read-only; paired remember, search, brief, stats subset, forget; CLI and scope passed')
