"""Only explicitly named disposable stores and export files; no transport."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json
from dataclasses import asdict

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src import device_namespaces as devices, share_export, session_dedupe
    db=Path(tmp)/'devices.db'
    store=Store(db);db.chmod(0o600)
    def add(text,scope=None):
        return store.add_memory(text,approval_state='operator_approved',source_type='benchmark',
            source_category='TOOL_VERIFIED',storage_policy='explicit',scope=scope)[0]
    def call(*args,fail=False):
        p=subprocess.run([ROOT/'cortex-bin','--sync',db,*args],text=True,capture_output=True,timeout=10,
                         env={'HOME':tmp,'PATH':''})
        assert p.returncode==int(fail),(args[0],p.returncode)
        if not fail:return json.loads(p.stdout)
    a=add('The eastern workshop uses copper bells.',{'device':'East Dock'})
    b=add('The western workshop uses glass bells.',{'device':'west'})
    c=add('All workshops use blue awnings.')
    for uid in (a,b):assert store.add_edge(c,uid,'related',evidence_type='manual',explanation='fixture')
    assert call('device-split','')==devices.split(store).as_dict()
    for device,own,foreign in [('East Dock',a,b),('west',b,a)]:
        assert call('visible',device)==devices.visible(store,device)
        assert call('own',device)==devices.visible(store,device,include_shared=False)
        assert call('neighbors',device,c)==[own]
        assert not call('neighbors',device,foreign)
    conn=store._conn
    uid=add('A brass compass belongs to the eastern workshop.')
    assert call('set-device',uid,'East Dock')==dict(ok=True,device='east-dock',scope={'device':'east-dock'})
    assert call('set-device',uid,'west')==dict(ok=False,reason='device conflict')
    assert call('visible','east dock')==devices.visible(store,'east dock')
    assert uid not in [i['id'] for i in call('visible','west')]
    assert not json.loads(subprocess.check_output([ROOT/'cortex-bin','--provider','cortex',db,'brass compass'],env={'PATH':''}))['evidence']
    restricted=add('The orchid station has a blue lens.',{'project':'orchid'})
    assert call('set-device',restricted,'East Dock')['scope']=={'project':'orchid','device':'east-dock'}
    assert restricted not in [i['id'] for i in call('visible','east dock')]
    assert call('sessions',a,b)==asdict(session_dedupe.admit(store,a,b))
    conn.execute('CREATE TABLE IF NOT EXISTS co_retrieval_observations(left_id TEXT,right_id TEXT,session_id TEXT)')
    for left,right,session in [(a,b,'one'),(b,a,'one'),(b,a,'two')]:
        conn.execute('insert into co_retrieval_observations(left_id,right_id,session_id) values(?,?,?)',(left,right,session));conn.commit()
        assert call('sessions',a,b)==asdict(session_dedupe.admit(store,a,b))
    path=add('The lantern archive is in /home/fiction/lamps with host 192.0.2.5 and user@fiction.example')
    sample='sk'+'-'+'x'*32
    unsafe=add('The unlabelled clock is mounted on the wall.')
    conn.execute('update memories set content=? where id=?',(sample,unsafe));conn.commit()
    # A valid v1 receipt is integrity evidence, not visibility evidence.
    from datetime import datetime, timezone
    instant=datetime(2026,1,1,tzinfo=timezone.utc)
    def reference_slice(label):
        target=Path(tmp)/(label+'.jsonl')
        receipt=share_export.export(store,target,ids=[c],at=instant)
        assert receipt['exported']==1 and share_export.verify(target)['ok']
        return target.read_bytes(), Path(str(target)+'.manifest.json').read_bytes()
    public=reference_slice('global')
    conn.execute("update memories set scope_json=json_object('channel','amber') where id=?",(c,))
    try:
        assert reference_slice('restricted')==public
    finally:
        conn.rollback()
    assert conn.execute('select scope_json from memories where id=?',(c,)).fetchone()[0]=='{}'
    print('Python v1: identical verified data and manifest before and after channel restriction')
    expected=Path(tmp)/'oracle.jsonl'; out=Path(tmp)/'native.jsonl'
    share_export.export(store,expected,ids=[c,path],mask_private_ips=True)
    ids=json.dumps([c,path,a,b,unsafe])
    manifest=call('export',out,ids)
    assert manifest['exported']==2 and manifest['refused']==3,manifest
    assert share_export.verify(out)['ok']
    assert list(map(json.loads,out.read_text().splitlines()))==list(map(json.loads,expected.read_text().splitlines()))
    for file in (out,Path(str(out)+'.manifest.json')):
        assert file.stat().st_mode & 0o077==0
        assert not any(value in file.read_text() for value in (a,b,sample,'192.0.2.5','/home/fiction','user@fiction'))
    call('export',out,ids,fail=True)
    call('export',Path(tmp)/'none','[]',fail=True)
    assert share_export.verify(out)['ok']
    from _cortex_bench_src import cross_project
    import os
    from unittest.mock import patch
    with patch.dict(os.environ,{'CORTEX_CROSS_PROJECT':'0'}):
        for project in ('delta','delta','epsilon'):
            add('The '+project+' exhibit has a stand number '+str(conn.total_changes),{'active_project':project})
        assert call('projects','delta')==cross_project.report(store,active_project='delta')
    for target in (out,expected):
        target.chmod(0o600);Path(str(target)+'.manifest.json').chmod(0o600)
        assert call('verify',target)==share_export.verify(target)
    out.write_bytes(out.read_bytes()+b'{}\n')
    assert call('verify',out)==share_export.verify(out) and not call('verify',out)['ok']
    out.chmod(0o644);call('verify',out,fail=True);out.chmod(0o600)
    alias=Path(tmp)/'link';alias.symlink_to(out)
    Path(str(alias)+'.manifest.json').write_bytes(Path(str(out)+'.manifest.json').read_bytes())
    Path(str(alias)+'.manifest.json').chmod(0o600)
    call('verify',alias,fail=True)
    conn.execute('UPDATE memories SET scope_json=? WHERE id=?',('{"device":"east","device":"west"}',a))
    conn.commit()
    assert call('device-split','')['unknown_scopes']==1
    assert a not in [item['id'] for item in call('own','east')]

    # Explicit local shared-use accounting: searches stay read-only and the
    # local ledger matches Python without copying shared text or touching source.
    src=Path(tmp)/'fleet-src.db'; dst=Path(tmp)/'fleet-dst.db'
    src_store=Store(src); dst_store=Store(dst)
    for target in (src,dst): target.chmod(0o600)
    def add_fleet(target,text):
        return target.add_memory(text,approval_state='operator_approved',source_type='benchmark',
            source_category='TOOL_VERIFIED',storage_policy='explicit')[0]
    def sync(target,*args,fail=False):
        payload=None
        if args[0]=='fleet-use':
            args,payload=args[:1],args[1]
        p=subprocess.run([ROOT/'cortex-bin','--sync',target,*args],text=True,input=payload,capture_output=True,timeout=10,
                         env={'HOME':tmp,'PATH':''})
        assert p.returncode==int(fail),(args[0],p.returncode,p.stderr)
        if fail: assert not p.stdout
        else: return json.loads(p.stdout)
    assert sync(src,'fleet-enable','north')['enabled']
    assert sync(dst,'fleet-enable','south')['enabled']
    shared_body='The amber workshop uses copper bells.'
    public=add_fleet(src_store,shared_body)
    local=add_fleet(dst_store,'The amber workshop uses silver bells.')
    preview=sync(src,'fleet-preview',dst,json.dumps([public]))
    digest=preview['digest']
    assert sync(src,'fleet-grant',dst,json.dumps([public,digest,'reviewer','team-reference']))['granted']
    query='amber workshop quartermaster'
    dst_rev=dst_store._conn.execute('PRAGMA data_version').fetchone()[0]
    src_rev=src_store._conn.execute('PRAGMA data_version').fetchone()[0]
    found=sync(dst,'fleet-search',src,query)
    assert dict(id=public,content=shared_body,origin='north',layer='shared') in found
    assert dst_store._conn.execute('PRAGMA data_version').fetchone()[0]==dst_rev
    assert src_store._conn.execute('PRAGMA data_version').fetchone()[0]==src_rev
    assert dst_store._conn.execute("SELECT count(*) FROM sqlite_master WHERE name='fleet_shared_usage'").fetchone()[0]==0
    local_only=json.dumps(dict(query=query,session_id='session-1',results=[
        dict(id=local,layer='local',score=0.25)]))
    assert sync(dst,'fleet-use',local_only)==[dict(id=local,layer='local',score=0.25)]
    assert dst_store._conn.execute('PRAGMA data_version').fetchone()[0]==dst_rev
    assert dst_store._conn.execute("SELECT count(*) FROM sqlite_master WHERE name='fleet_shared_usage'").fetchone()[0]==0
    assert sync(dst,'fleet-use',json.dumps(dict(query=query,session_id='session-1',results=[])))==[]
    assert dst_store._conn.execute('PRAGMA data_version').fetchone()[0]==dst_rev
    assert dst_store._conn.execute("SELECT count(*) FROM sqlite_master WHERE name='fleet_shared_usage'").fetchone()[0]==0
    request=json.dumps(dict(query=query,session_id='session-1',results=[
        dict(id=public,layer='shared',score=0.5),dict(id=local,layer='local',score=0.25)]))
    assert sync(dst,'fleet-use',request)==[dict(id=local,layer='local',score=0.25)]
    rows=dst_store._conn.execute('SELECT tenant,memory_id,query,score,event,session_id,created_at FROM fleet_shared_usage').fetchall()
    assert len(rows)==1 and rows[0][:6]==('south',public,query,0.5,'injected','session-1'),rows
    assert len(rows[0][6])==29 and rows[0][6].endswith('+00:00')
    assert dst_store._conn.execute('PRAGMA data_version').fetchone()[0]!=dst_rev
    assert src_store._conn.execute('PRAGMA data_version').fetchone()[0]==src_rev
    assert src_store._conn.execute("SELECT count(*) FROM sqlite_master WHERE name='fleet_shared_usage'").fetchone()[0]==0
    assert not dst_store._conn.execute('SELECT 1 FROM memories WHERE content=?',(shared_body,)).fetchall()
    from _cortex_bench_src import fleet as pyfleet
    from types import SimpleNamespace
    py_memory=pyfleet.FleetMemory(pyfleet.FleetConfig(tenant='south',local_db=Path(tmp)/'py-fleet.db'),open_shared=False)
    try:
        local_hit=SimpleNamespace(memory={'id':local},score=0.25,layer='local')
        shared_hit=SimpleNamespace(memory={'id':public},score=0.5,layer='shared')
        assert py_memory.audit_results([local_hit],query=query,session_id='session-1')==[local_hit]
        assert py_memory.local_store._conn.execute('SELECT count(*) FROM fleet_shared_usage').fetchone()[0]==0
        assert py_memory.audit_results([shared_hit,local_hit],query=query,session_id='session-1')==[local_hit]
        expected=py_memory.local_store._conn.execute('SELECT tenant,memory_id,query,score,event,session_id FROM fleet_shared_usage').fetchone()
        assert tuple(rows[0][:6])==tuple(expected),(rows[0],expected)
    finally:
        py_memory.close()
    for bad in [json.dumps(dict(query=query,session_id='s',results=[dict(id=public,layer='shared')])),
                json.dumps(dict(query=query,session_id='s',results=[dict(id=public,layer='shared',score='x')])),
                json.dumps(dict(query=query,session_id='s',extra=1,results=[])),
                json.dumps(dict(query='sk-'+'q'*32,session_id='s',results=[dict(id=public,layer='shared',score=0.5)])),
                json.dumps(dict(query=query,session_id='sk-'+'s'*32,results=[dict(id=public,layer='shared',score=0.5)])),
                json.dumps(dict(query=query,session_id='s',results=[dict(id='sk-'+'i'*32,layer='shared',score=0.5)]))]:
        sync(dst,'fleet-use',bad,fail=True)
    assert dst_store._conn.execute('SELECT count(*) FROM fleet_shared_usage').fetchone()[0]==1
    dst_store._conn.execute("CREATE TRIGGER fail_fleet_use BEFORE INSERT ON fleet_shared_usage WHEN NEW.memory_id='rollback-second' BEGIN SELECT RAISE(ABORT,'fixture'); END")
    dst_store._conn.commit()
    partial=json.dumps(dict(query=query,session_id='s',results=[
        dict(id='rollback-first',layer='shared',score=0.5),
        dict(id='rollback-second',layer='shared',score=0.5)]))
    sync(dst,'fleet-use',partial,fail=True)
    assert dst_store._conn.execute('SELECT count(*) FROM fleet_shared_usage').fetchone()[0]==1
    assert not dst_store._conn.execute("SELECT 1 FROM fleet_shared_usage WHERE memory_id IN ('rollback-first','rollback-second')").fetchall()
    dst_store._conn.execute('DROP TRIGGER fail_fleet_use')
    dst_store._conn.commit()
    both=json.dumps(dict(query=query,session_id='session-2',results=[
        dict(id='rollback-first',layer='shared',score=0.5),
        dict(id='rollback-second',layer='shared',score=0.25)]))
    assert sync(dst,'fleet-use',both)==[]
    extra=dst_store._conn.execute("SELECT tenant,memory_id,query,score,session_id,created_at FROM fleet_shared_usage WHERE session_id='session-2' ORDER BY usage_id").fetchall()
    assert [tuple(row[:5]) for row in extra]==[
        ('south','rollback-first',query,0.5,'session-2'),
        ('south','rollback-second',query,0.25,'session-2')]
    assert len(extra)==2 and extra[0][5]==extra[1][5]
    assert len(extra[0][5])==29 and extra[0][5].endswith('+00:00')
    with dst_store._conn:
        dst_store._conn.execute("INSERT INTO meta(key,value) VALUES('blood_privacy_pause','1')")
    sync(dst,'fleet-use',local_only,fail=True)
    sync(dst,'fleet-use',request,fail=True)
    assert dst_store._conn.execute('SELECT count(*) FROM fleet_shared_usage').fetchone()[0]==3
    src_store.close();dst_store.close()
    store.close()
    print('device rows, hidden neighbors, session dedupe, export redaction, checksum and overwrite refusal passed')
    print('fleet shared-use accounting matched Python locally while read-only search and source exclusion held')
