"""RTBF: compare pinned preview and receipt, never touch an existing store."""
from reader import ROOT, Path, isolate, add, read, tempfile, subprocess, json
import os

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'fixture.db'
    Store=isolate(tmp)
    from _cortex_bench_src import rtbf, legal_hold
    os.environ['CORTEX_RTBF_SALT']='disposable'
    subject='Linden Example'
    def seed(store):
        a=add(store,subject+' uses the orange lantern.')
        b=add(store,'Copper Bay uses a green compass.')
        store.add_edge(a,b,'relates_to',evidence_type='fixture')
        for uid in (a,b):
            store._conn.execute("INSERT INTO memory_embeddings VALUES(?,'fixture',1,?,datetime('now'))",(uid,bytes(4)))
        store._conn.commit()
        return a,b
    def run(*args,fail=False):
        p=subprocess.run([ROOT/'cortex-bin','--erase',db,subject,*args],capture_output=True,
                         env={'HOME':tmp,'PATH':'','CORTEX_RTBF_SALT':'disposable'},timeout=8)
        assert p.returncode==int(fail) and not p.stderr,(args,p.returncode,p.stderr)
        if fail:
            assert not p.stdout
            return
        assert subject.encode() not in p.stdout and a.encode() not in p.stdout
        return json.loads(p.stdout)
    oracle=Store(Path(tmp)/'oracle.db')
    x,y=seed(oracle)
    expected=rtbf.purge(oracle,subject,confirm=subject)
    oracle.close()
    store=Store(db)
    db.chmod(0o600)
    a,b=seed(store)
    c=store._conn
    assert legal_hold.place(store,[a],reason='fixture').placed==[a]
    held=run()
    assert held['blocked']==1
    run('--confirm',subject,held['preview'],fail=True)
    assert legal_hold.release(store,a)
    assert legal_hold.place(store,[b],reason='fixture').placed==[b]
    c.execute('UPDATE memories SET supersedes_id=? WHERE id=?',(a,b));c.commit()
    assert not rtbf.preview(store,subject).held
    assert run()['blocked']==1
    run('--confirm',subject,run()['preview'],fail=True)
    assert store.get_memory(a) and store.get_memory(b)
    c.execute('UPDATE memories SET supersedes_id=NULL WHERE id=?',(b,));c.commit()
    plan=run()
    assert plan['blocked']==0 and plan['matched']==1
    assert plan['counts']==dict(expected['purged'],memory_fts=1,memory_embeddings=1),(plan,expected)
    run('--confirm','wrong',plan['preview'],fail=True)
    run('--confirm',subject,held['preview'],fail=True)
    c.execute("create trigger stop before delete on memories begin select raise(abort,'stop');end");c.commit()
    run('--confirm',subject,plan['preview'],fail=True)
    assert run()==plan and read(db,'fts','lantern')[0]['id']==a
    c.execute('drop trigger stop');c.commit()
    # Force a failure at the last write, after all DELETE statements.
    c.execute("CREATE TABLE rtbf_certificates(certificate_id TEXT PRIMARY KEY, subject_hash TEXT, matched INTEGER CHECK(matched<0),purged_json TEXT,note TEXT,created_at TEXT)")
    c.commit()
    run('--confirm',subject,plan['preview'],fail=True)
    assert run()==plan and read(db,'fts','lantern')[0]['id']==a
    c.execute('drop table rtbf_certificates');c.commit()
    receipt=run('--confirm',subject,plan['preview'])
    assert receipt['purged']==plan['counts'] and receipt['rows']==sum(plan['counts'].values())
    assert receipt['subject_hash']==expected['subject_hash']
    store.close()
    store=Store(db)
    assert rtbf.fulfilled(store,subject) and rtbf.certificates(store)[0]['certificate']==receipt['certificate']
    assert not store.get_memory(a) and store.get_memory(b) and b in legal_hold.held_ids(store)
    c=store._conn
    assert c.execute("SELECT count(*) FROM memory_fts WHERE memory_fts MATCH 'lantern'").fetchone()[0]==0
    assert [v[0] for v in c.execute('select memory_id from memory_embeddings')]==[b]
    assert not c.execute('pragma foreign_key_check').fetchall()
    run('--confirm',subject,plan['preview'],fail=True)
    subprocess.run([ROOT/'cortex-bin','--write-db',db,'remember',a,'A fresh unrelated umbrella.'],check=True,env={'HOME':tmp,'PATH':''})
    assert not read(db,'fts','lantern') and read(db,'fts','umbrella')[0]['id']==a
    store.close()
    print('P-SEC-03 counts, held successor refusal, rollback, restart, receipt and safe ID reuse passed')
