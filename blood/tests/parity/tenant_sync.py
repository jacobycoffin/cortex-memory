"""Disposable operator stores only. Never discover a device, profile or service."""
import sqlite3
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    from _cortex_bench_src import cross_project, namespace, fleet, session_dedupe
    root = Path(tmp).resolve()
    src, dst, third, twin = [root / n for n in ('north','south','west','south-copy')]
    stores = {db: Store(db) for db in (src,dst,third,twin)}
    for db in stores:
        db.chmod(0o600)

    def run(*args, fail=False):
        result = subprocess.run([ROOT/'cortex-bin', *args], env={'HOME':tmp,'PATH':''},
                                capture_output=True, text=True, timeout=10)
        assert result.returncode == int(fail), (args[:3],result.returncode,result.stderr)
        if fail:
            assert not result.stdout
        elif result.stdout.strip() != 'OK':
            return json.loads(result.stdout)

    def sync(db, *args, **kw):
        return run('--sync', db, *args, **kw)

    def add(db, text, scope=None, source='benchmark'):
        return stores[db].add_memory(text, scope=scope, source_type=source,
            approval_state='operator_approved', source_category='TOOL_VERIFIED',
            storage_policy='explicit')[0]

    c = stores[src]._conn
    body = 'The amber workshop uses copper bells.'
    public = add(src, body)
    private = add(src, 'The northern exhibit has copper bells.',
                  {'namespaces':['Work','build'],'device':'Dock','channel':'team'})
    # The Python writer stringifies lists. Exercise actual JSON arrays explicitly.
    c.execute("UPDATE memories SET scope_json=json_set(scope_json,'$.namespaces',json_array('Work','build')) WHERE id=?",(private,))
    c.commit()
    foreign = add(src, 'The western exhibit has copper bells.', {'domain':'personal'})
    for uid in (private,foreign):
        assert stores[src].add_edge(public, uid, 'related', evidence_type='manual', explanation='fixture')
    for device, channel, labels, expected in [
        ('dock','team',['WORK'],[private]), ('dock','team',['build'],[private]),
        ('dock','team',['personal'],[foreign]), ('','team',['work'],[]),
        ('west','team',['work'],[]), ('dock','other',['work'],[]), ('dock','team',[],[])]:
        ctx = json.dumps(dict(device=device,channel=channel,namespaces=labels))
        got=sync(src,'scoped',ctx)
        assert {x['id'] for x in got} == {public,*expected}, (ctx,got,expected)
        assert sync(src,'scoped',ctx,public) == expected
        if labels:
            assert namespace.admissible({'scope':{'domain':'personal'}},labels) == (foreign in expected)
    sync(src,'scoped','{"device":"east","device":"dock","channel":"team","namespaces":["work"]}',fail=True)
    ctx=json.dumps(dict(device='dock',channel='team',namespaces=['work','build']))
    for scope in ['{"domain":"work","domain":"build"}','{"domain":"work","extra":"z"}',
                  '{"namespace":["work",4]}','{"device":null}', '{"domain":[]}']:
        c.execute('UPDATE memories SET scope_json=? WHERE id=?',(scope,private))
        c.commit()
        assert private not in {x['id'] for x in sync(src,'scoped',ctx)}
    assert sync(src,'session-report','') == session_dedupe.report(stores[src])
    c.execute('CREATE TABLE co_retrieval_observations(left_id TEXT,right_id TEXT,session_id TEXT)')
    c.execute('INSERT INTO co_retrieval_observations VALUES(?,?,?)',(*sorted([public,private]),'a'))
    c.commit()
    assert sync(src,'session-report','') == session_dedupe.report(stores[src])
    c.execute('INSERT INTO co_retrieval_observations VALUES(?,?,?)',(private,public,'  '))
    c.commit()
    assert not sync(src,'sessions',public,private)['allowed']
    phrase = 'Violet windmill spindle repairs'
    bridge = add(src, phrase, {'active_project':'mill'})
    query = 'violet windmill spindle repairs'
    expected = [x.as_dict() for x in cross_project.find(stores[src],query,active_project='dock')]
    assert sync(src,'bridges','["dock","mill"]',query) == expected and expected[0]['memory_id']==bridge
    assert not sync(src,'bridges','["dock","mill"]','violet spindle')
    assert not sync(src,'bridges','["dock","west"]',query)
    sync(src,'bridges','["mill","mill"]',query,fail=True)

    def search(db=dst, fail=False):
        return sync(db,'fleet-search',src,'amber workshop',fail=fail)

    search(fail=True)
    for name in fleet.DENY_TENANTS:
        sync(src,'fleet-enable',name,fail=True)
    for db, name in zip(stores,('north','south','west','south')):
        assert sync(db,'fleet-enable',name)['enabled']
    assert not search()
    policy = fleet.PromotionPolicy(tenant='north')
    for text, source in [('The harbor has a balance of 19 dollars.', 'benchmark'),
                         ('The harbor uses blue sails.', 'invoice')]:
        assert not policy.inspect(dict(content=text,source_type=source)).allowed
        sync(src,'fleet-preview',dst,json.dumps([add(src,text,source=source)]),fail=True)
    for uid in (private,foreign,bridge):
        sync(src,'fleet-preview',dst,json.dumps([uid]),fail=True)
    preview = sync(src,'fleet-preview',dst,json.dumps([public]))
    assert preview['content']==body and not search()
    digest = preview['digest']

    def grant(actor='reviewer', db=dst, fail=False):
        return sync(src,'fleet-grant',db,json.dumps([public,digest,actor,'team-reference']),fail=fail)

    for actor in ('agent','SELF',public,''):
        grant(actor,fail=True)
    grant(db=third,fail=True)
    grant(db=twin,fail=True)
    c.execute("UPDATE memories SET content='The amended amber workshop uses glass bells.' WHERE id=?",(public,))
    c.commit()
    grant(fail=True)
    c.execute('UPDATE memories SET content=? WHERE id=?',(body,public))
    c.commit()
    c.execute("CREATE TRIGGER ignored_grant BEFORE INSERT ON blood_grants BEGIN SELECT raise(ignore); END")
    c.commit()
    grant(fail=True)
    assert not search()
    c.execute('DROP TRIGGER ignored_grant')
    c.commit()
    assert grant()['granted']
    grant(fail=True)
    assert search()==[dict(id=public,content=body,origin='north',layer='shared')]
    assert not search(third) and not search(twin)
    assert not stores[dst]._conn.execute('SELECT id FROM memories').fetchall()
    local = add(dst,body.upper())
    assert [r['id'] for r in search()]==[local]
    stores[dst]._conn.execute("UPDATE memories SET state='archived'")
    stores[dst]._conn.commit()
    for clause in ["scope_json=json_object('device','east')", "state='archived'",
                   "approval_state='unreviewed'", "content='The amber workshop changed.'"]:
        c.execute('UPDATE memories SET '+clause+' WHERE id=?',(public,))
        c.commit()
        assert not search()
        c.execute("UPDATE memories SET scope_json='{}',state='active',approval_state='operator_approved',content=? WHERE id=?",(body,public))
        c.commit()
    assert search()
    sync(src,'fleet-revoke',digest)
    assert not search() and sync(src,'fleet-audit','north')[0]['revoked']
    grant(fail=True)
    new_preview=sync(src,'fleet-preview',dst,json.dumps([public]))
    assert new_preview['digest']!=digest
    digest=new_preview['digest']
    assert grant()['granted'] and search()
    c.execute("UPDATE memory_recall_memberships SET revoked_at=datetime('now') WHERE memory_id=?",(public,))
    c.commit()
    assert not search()
    uid = add(src,'The amber workshop keeps ceramic bowls.')
    proof = sync(src,'fleet-preview',dst,json.dumps([uid]))['digest']
    sync(src,'fleet-grant',dst,json.dumps([uid,proof,'reviewer','reference']))
    assert search()
    sync(dst,'fleet-disable','south')
    search(fail=True)
    sync(dst,'fleet-enable','south')
    assert not search()
    sync(src,'fleet-disable','north')
    sync(src,'fleet-enable','north')
    assert not search()
    assert not c.execute('PRAGMA foreign_key_check').fetchall()
    for store in stores.values():
        store.close()
    print('namespace intersection, graph isolation, sessions, project bridges, two-sided fleet opt-in, review, suppression, revocation and identity rotation passed')

    db, mac, phone = [root / n for n in ('profile','mac','phone')]
    run('--init-db',db)
    def queue(q,*args,**kw):
        return run('--queue',q,*args,**kw)
    for q in (mac,phone):
        queue(q,'init',db,'local')
    uid='offline-'+queue(mac,'enqueue',body)['key']
    db.rename(root/'original')
    run('--init-db',db)
    queue(mac,'drain',db,fail=True)
    assert queue(mac,'status')[0]['entries']==1
    with sqlite3.connect(db) as substitute:
        assert not substitute.execute('SELECT 1 FROM memories').fetchall()
    substitute.close()
    db.rename(root/'replacement')
    (root/'original').rename(db)
    assert queue(mac,'drain',db)['drained']==1
    def base():
        return sync(db,'offline-base',uid)
    def change(q,revision,text='',op='correct',fail=False):
        return queue(q,'change',json.dumps(dict(id=uid,revision=revision,text=text,op=op)),fail=fail)
    rev=base()
    first='The amber workshop uses bronze bells.'
    second='The amber workshop uses glass bells.'
    db.rename(root/'unmounted')
    change(mac,rev,'sk-'+'q'*32,fail=True)
    change(mac,rev,first)
    assert not change(mac,rev,first)['queued']
    conflict=change(phone,rev,second)
    queue(phone,'drain',db,fail=True)
    (root/'unmounted').rename(db)
    # Simulate a crash between the target commit and the acknowledgement.
    blocker=sqlite3.connect(mac,isolation_level=None)
    blocker.execute("CREATE TRIGGER fail_ack BEFORE DELETE ON pending BEGIN SELECT raise(abort,'lost ack'); END")
    queue(mac,'drain',db,fail=True)
    blocker.execute('DROP TRIGGER fail_ack')
    blocker.close()
    assert queue(mac,'drain',db)['drained']==0
    for _ in range(2):
        assert queue(phone,'drain',db)['parked']==1
    assert queue(phone,'conflicts','')==[dict(key=conflict,attempts=1,reason='conflict')]
    queue(phone,'retry',conflict)
    assert queue(phone,'drain',db)['parked']==1
    queue(phone,'withdraw',conflict)
    conn=sqlite3.connect(db,isolation_level=None)
    def state():
        return conn.execute('SELECT content,state FROM memories WHERE id=?',(uid,)).fetchone()
    assert state()==(first,'active')
    rev=base()
    change(phone,rev,second)
    change(mac,rev,op='archive')
    assert queue(mac,'drain',db)['drained']==1 and state()==(first,'archived')
    assert queue(phone,'drain',db)['parked']==1 and state()==(first,'archived')
    change(mac,rev,op='archive')
    assert queue(mac,'drain',db)['drained']==0
    change(mac,base(),op='restore')
    assert queue(mac,'drain',db)['drained']==1 and state()==(first,'active')
    assert conn.execute('SELECT count(*) FROM memory_versions').fetchone()==(4,)
    assert not conn.execute('PRAGMA foreign_key_check').fetchall()
    conn.close()
    print('two offline devices, stale correction, explicit retry and withdrawal, archive propagation, replay and restore passed')

    from _cortex_bench_src import offline_queue
    pending = root/'incoming.jsonl'
    stage = root/'stage'
    queue(stage,'init',db,'stage')
    change(stage,base(),first,fail=True)
    offline_queue.enqueue(pending,content='The green lighthouse has a violet lens.')
    pending.chmod(0o600)
    original=pending.read_text()
    queue(mac,'import-jsonl',pending,fail=True)
    for bad in ['{}',original.replace('violet','amber'), original.replace('"key":','"key":"bad","key":')]:
        pending.write_text(original+bad)
        queue(stage,'import-jsonl',pending,fail=True)
        assert queue(stage,'status')[0]['entries']==0
    pending.write_text(original)
    assert queue(stage,'import-jsonl',pending)==dict(added=1,duplicates=0,size=1)
    assert queue(stage,'import-jsonl',pending)==dict(added=0,duplicates=1,size=1)
    assert queue(stage,'drain',db)['drained']==1
    assert not run('--provider','cortex',db,'green lighthouse')['evidence']
    print('private JSONL, rollback, idempotent import into review only passed')
