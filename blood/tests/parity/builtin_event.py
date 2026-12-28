from reader import ROOT, Path, isolate, tempfile, subprocess, json
import os,sys,yaml

def offline(event,args):
    if event in ('socket.connect','socket.getaddrinfo','socket.sendto'):
        raise AssertionError('network attempted')

sys.addaudithook(offline)
with tempfile.TemporaryDirectory() as tmp:
    src=Path(os.environ['CORTEX_SRC'])
    os.environ.clear()
    os.environ.update(CORTEX_SRC=str(src),PATH=os.defpath,TMPDIR=tmp)
    Store=isolate(tmp)
    import _cortex_bench_src as ref
    manifest=yaml.safe_load((src/'plugin.yaml').read_text())
    class Registry:
        def register_memory_provider(self,p):self.provider=p
        def register_hook(self,name,fn):self.hook=(name,fn)
    ctx=Registry()
    ref.register(ctx)
    provider=ctx.provider
    assert provider.name==manifest['name']=='cortex' and manifest['version']==ref.__version__
    assert ctx.hook==('transform_llm_output',provider.transform_llm_output)
    assert all(callable(getattr(provider,k)) for k in manifest['hooks'])
    a,b=[Path(tmp)/k for k in ('oracle.db','native.db')]
    provider._explicit_config.update(db_path=str(a),background_preload=False,semantic_fusion_weight=0,
                                     warm_embeddings=False,cross_session_continuity=False,memory_receipts=False)
    provider.initialize('synthetic',hermes_home=tmp)
    native=Store(b);b.chmod(0o600)
    source=provider._store._conn
    assert Path(source.execute('pragma database_list').fetchone()[2])==a
    text='The cedar workshop uses a violet lantern.'
    env=dict(HOME=tmp,PATH='',CORTEX_BLOOD_WRITES='yes',CORTEX_BLOOD_SESSION='synthetic')
    def event(action,target,content,**cfg):
        return subprocess.run([ROOT/'cortex-bin','--provider-event',manifest['name'],b,action,target,content],
                              env=dict(env,**cfg),capture_output=True,text=True,timeout=8)
    def snapshot(db):
        for table in ('memories','memory_fts','memory_write_decisions'):
            assert db.execute('select count(*) from '+table).fetchone()[0]==0
        result=[]
        for r in db.execute('select * from memory_creation_proposals order by rowid'):
            row=dict(r)
            for key in ('proposal_id','first_seen_at','last_seen_at'): assert row.pop(key)
            for key in ('candidate_json','assessment_json'): row[key]=json.loads(row[key])
            result.append(row)
        return result
    db=native._conn
    for action,target,content in [('add','user',text),('replace','user',text),('add','memory',text),
                                  ('replace','memory','Copper doors open slowly.'),
                                  ('add','memory','It uses a brass latch for winter storage.')]:
        provider.on_memory_write(action,target,content)
        p=event(action,target,content)
        assert (p.returncode,p.stdout,p.stderr)==(0,'PENDING\n',''),(action,target,p.returncode)
        for x,y in zip(snapshot(source),snapshot(db),strict=True):
            assert x==y,[(k,x[k],y[k]) for k in x if x[k]!=y[k]]
    before=snapshot(db)
    assert len(before)==4 and before[0]['recurrence_count']==2
    for extra in [dict(CORTEX_BLOOD_WRITES='no'),dict(CORTEX_BLOOD_CHANNEL='amber'),dict(CORTEX_BLOOD_SESSION='')]:
        assert event('add','memory',text,**extra).returncode==1
    secret='sk-'+'x'*32
    assert event('replace','user',text+' '+secret).stdout=='REFUSED\n'
    assert db.execute('select count from secret_refusals').fetchone()[0]==1
    # Review a disposable copy. The operator can decide a native built-in
    # proposal, but edited provenance or scope must never gain admission.
    review_db = Path(tmp)/'review.db'
    review = Store(review_db)
    review_db.chmod(0o600)
    db.backup(review._conn)
    conn = review._conn
    pid, original = conn.execute(
        "SELECT proposal_id,candidate_json FROM memory_creation_proposals WHERE kind='preference'"
    ).fetchone()
    def decide(action, ok, proposal=pid):
        args = (['--db',review_db,'review','approve',proposal] if action=='remember'
                else ['--write-db',review_db,'review',proposal,action])
        result = subprocess.run([ROOT/'cortex-bin',*args],
                                env=env, capture_output=True, timeout=8)
        assert result.returncode == (0 if ok else 2 if action=="remember" else 1), result.returncode
    with conn:
        conn.execute("UPDATE memory_creation_proposals SET candidate_json=json_set(candidate_json,'$.scope.channel','other') WHERE proposal_id=?", (pid,))
    decide('remember', False)
    assert conn.execute('SELECT count(*) FROM memories').fetchone()[0] == 0
    with conn:
        conn.execute("UPDATE memory_creation_proposals SET candidate_json=? WHERE proposal_id=?", (original,pid))
    decide('remember', False, pid[:12])
    decide('promote', False)
    decide('remember', True)
    assert tuple(conn.execute('SELECT kind,source_type,approval_state FROM memories').fetchone()) == (
        'preference','builtin_memory','operator_approved')
    decide('undo', True)
    assert conn.execute('SELECT state FROM memories').fetchone()[0] == 'archived'
    review.close()
    with db: db.execute("create trigger stop before update on memory_creation_proposals begin select raise(abort,'stop'); end")
    assert event('replace','user',text).returncode==1
    assert snapshot(db)==before and not any(secret.encode() in path.read_bytes() for path in Path(tmp).glob('native.db*'))
    # A remove event carries text but no memory ID. The pinned implementation
    # archives an unrelated, pinned, channel-bound record. Never mirror that.
    uid,created=provider._store.add_memory(text,source_type='benchmark',source_category='TOOL_VERIFIED',
                                         scope={'channel':'amber'},approval_state='operator_approved',storage_policy='explicit')
    assert created
    provider._store.set_pinned(uid,True)
    source.backup(db)
    def state(conn):
        return tuple(conn.execute('select state,pinned,source_type,scope_json from memories where id=?',(uid,)).fetchone())
    initial=state(db)
    assert initial[:3]==('active',1,'benchmark') and json.loads(initial[3])=={'channel':'amber'}
    provider.on_memory_write('remove','user',text)
    assert state(source)==('archived',*initial[1:])
    assert event('remove','user',text).returncode!=0 and state(db)==initial
    assert not db.execute('select 1 from lifecycle_events where memory_id=?',(uid,)).fetchone()
    def refuse_remove(target,content):
        version=db.execute('pragma data_version').fetchone()[0]
        before=db.serialize()
        p=event('remove',target,content)
        assert (p.returncode,p.stdout,p.stderr)==(1,'','')
        assert db.execute('pragma data_version').fetchone()[0]==version and db.serialize()==before
    refuse_remove('user',text)
    # Even a reviewed, unique, same-session built-in is not an archive grant.
    content='Copper doors open slowly.'
    pid=source.execute('select proposal_id from memory_creation_proposals where content=?',(content,)).fetchone()[0]
    provider._store.review_memory_creation(pid,'remember')
    source.backup(db)
    rows=db.execute('select id,state,source_type,approval_state,pinned from memories where content=?',(content,)).fetchall()
    assert len(rows)==1 and tuple(rows[0])[1:]==('active','builtin_memory','operator_approved',0),list(map(tuple,rows))
    refuse_remove('memory',content)
    provider.on_memory_write('remove','memory',content)
    assert source.execute('select state from memories where id=?',(rows[0][0],)).fetchone()[0]=='archived'
    with db:
        db.execute('update memories set pinned=1 where id=?',(rows[0][0],))
    refuse_remove('memory',content)
    with db:
        db.execute('update memories set pinned=0,protected=1 where id=?',(rows[0][0],))
    refuse_remove('memory',content)
    with db:
        db.execute('update memories set protected=0 where id=?',(rows[0][0],))
        columns=[row[1] for row in db.execute('pragma table_info(memories)') if row[1]!='id']
        names=','.join(columns)
        db.execute(f"insert into memories(id,{names}) select 'duplicate',{names} from memories where id=?",(rows[0][0],))
    assert db.execute('select count(*) from memories where content=?',(content,)).fetchone()[0]==2
    refuse_remove('memory',content)
    refuse_remove('user',content)
    native.close();provider.shutdown()
    print('Provider manifest, builtin add/replace, pending assessment, recurrence, isolation and refusal passed')
    print('Pinned Python archived unrelated pinned amber record on remove; native withheld')
