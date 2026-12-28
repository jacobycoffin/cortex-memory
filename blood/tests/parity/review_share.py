"""Two independent synthetic stores. No transport or implicit sender trust."""
import hashlib
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    home = Path(tmp).resolve()
    src, dst = home/'src.db', home/'dst.db'
    sender, receiver = Store(src), Store(dst)
    for db in (src,dst): db.chmod(0o600)
    c = receiver._conn
    path = home/'bundle'
    text = 'The eastern workshop uses copper bells.'
    uid = sender.add_memory(text, approval_state='operator_approved',source_type='benchmark',
                            source_category='TOOL_VERIFIED',storage_policy='explicit')[0]
    def call(op,arg,fail=False):
        db = src if op in ('export-v2','export-channel-v2') else dst
        before = c.execute('pragma data_version').fetchone()[0]
        p = subprocess.run([ROOT/'cortex-bin','--sync',db,op,path,arg],env={'HOME':tmp,'PATH':''},
                           text=True,capture_output=True,timeout=8)
        assert p.returncode==int(fail),(op,p.returncode,p.stderr)
        if fail:
            assert not p.stdout and before==c.execute('pragma data_version').fetchone()[0]
        else: return json.loads(p.stdout)
    def export(channel='amber',fail=False):
        return call('export-v2',json.dumps(['dock',channel,uid]),fail)
    export('',True)
    for scope in ({'channel':'amber'},{'device':'dock'}):
        sender._conn.execute('update memories set scope_json=?',(json.dumps(scope),))
        sender._conn.commit()
        export(fail=True)
        assert not path.exists()
    sender._conn.execute("update memories set scope_json='{}'")
    sender._conn.commit()
    def channel_export(channel,fail=False):
        return call('export-channel-v2',json.dumps(['dock',channel,uid]),fail)
    channel_export('amber',True)
    for scope in ('{"channel":"blue"}','{"channel":"amber","device":"dock"}',
                  '{"channel":"amber","channel":"blue"}'):
        sender._conn.execute("update memories set scope_json=?",(scope,))
        sender._conn.commit()
        channel_export('amber',True)
        assert not path.exists()
    sender._conn.execute("update memories set scope_json=json_object('channel','amber')")
    sender._conn.commit()
    channel_export('blue',True)
    sender._conn.execute('CREATE TABLE legal_holds(memory_id TEXT,released_at TEXT)')
    sender._conn.execute('INSERT INTO legal_holds VALUES(?,NULL)',(uid,))
    sender._conn.commit()
    channel_export('amber',True)
    assert not path.exists()
    sender._conn.execute("UPDATE legal_holds SET released_at=datetime('now')")
    sender._conn.commit()
    bound=channel_export('amber')['sha256']
    assert json.loads(path.read_text())['audience']=='amber'
    path.unlink()
    sender._conn.execute("update memories set scope_json='{}'")
    sender._conn.commit()
    digest=export()['sha256']
    assert bound==digest
    original=path.read_bytes()
    assert hashlib.sha256(original).hexdigest()==digest and path.stat().st_mode&0o077==0
    call('accept-v2',digest,True)
    for bad in [b'{}',original.replace(b'"amber"',b'""'),original.replace(b'"dock"',b'""'),
                original.replace(b'"amber"',b'"amber","audience":"blue"'),
                original.replace(b'cortex-share-2',b'cortex-share-1'),original.replace(b'copper',('sk-'+'q'*32).encode())]:
        path.write_bytes(bad)
        call('review-v2',hashlib.sha256(bad).hexdigest(),True)
    path.write_bytes(original)
    review=call('review-v2',digest)
    assert review['review']==dict(format='cortex-share-2',origin='dock',audience='amber',source_id=uid,text=text)
    assert not c.execute('select 1 from memories').fetchall()
    token=review['token']
    for field in (b'amber',b'dock',b'copper'):
        path.write_bytes(original.replace(field,b'blue'))
        call('review-v2',digest,True)
        call('accept-v2',token,True)
    path.write_bytes(original)
    call('accept-v2','0'*64,True)
    c.execute("create trigger abort_import before insert on memory_presentations begin select raise(abort,'rollback'); end")
    c.commit()
    call('accept-v2',token,True)
    for table in ('memories','memory_versions','memory_fts','memory_context_terms'):
        assert not c.execute('select 1 from '+table).fetchall()
    c.execute('drop trigger abort_import');c.commit()
    local=call('accept-v2',token)['id']
    call('accept-v2',token,True)
    call('review-v2',digest,True)
    row=c.execute('select content,source_ref,scope_json from memories where id=?',(local,)).fetchone()
    assert row[0]==text and json.loads(row[1])==dict(origin='dock',source_id=uid,sha256=digest)
    assert json.loads(row[2])=={'channel':'amber'}
    assert not c.execute('pragma foreign_key_check').fetchall()
    for audience in ('','blue','amber'):
        req=[dict(jsonrpc='2.0',id=1,method='initialize'),dict(jsonrpc='2.0',id=2,method='tools/call',
             params=dict(name='context_brief',arguments=dict(query='copper bells',channel='amber')))]
        out=subprocess.check_output([ROOT/'cortex-bin','--mcp','--db',dst],env=dict(HOME=tmp,PATH='',CORTEX_BLOOD_CHANNEL=audience),
            input=''.join(json.dumps(x)+'\n' for x in req),text=True,timeout=8)
        assert not json.loads(out.splitlines()[-1])['result'].get('isError')
        assert (text in out)==(audience=='amber'),out
    def transition(op,proof=digest,fail=False):
        before=c.execute('pragma data_version').fetchone()[0]
        p=subprocess.run([ROOT/'cortex-bin','--sync',dst,op,local,proof],env={'HOME':tmp,'PATH':''},
                         text=True,capture_output=True,timeout=8)
        assert p.returncode==int(fail),(op,p.stderr)
        if fail:
            assert not p.stdout and before==c.execute('pragma data_version').fetchone()[0]
        else:
            return json.loads(p.stdout)['state']
    transition('revoke-v2','0'*64,True)
    assert transition('revoke-v2')=='archived'
    transition('revoke-v2',fail=True)
    call('review-v2',digest,True)
    def visible():
        return text in subprocess.check_output([ROOT/'cortex-bin','--mcp','--db',dst],
            env=dict(HOME=tmp,PATH='',CORTEX_BLOOD_CHANNEL='amber'),
            input=''.join(json.dumps(x)+'\n' for x in req),text=True,timeout=8)
    assert not visible()
    c.execute("UPDATE memories SET scope_json=json_object('channel','blue')")
    c.commit()
    transition('restore-v2',fail=True)
    c.execute("UPDATE memories SET scope_json=json_object('channel','amber')")
    c.commit()
    assert transition('restore-v2')=='active' and visible()
    sender.close();receiver.close()
    print('v2: private export, explicit digest, audience and origin, review, tamper, rollback, replay and MCP isolation passed')
