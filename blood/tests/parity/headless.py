"""Compare schema-1 status objects with the offline pinned Rust CLI."""
from reader import ROOT, Path, isolate, add, tempfile, subprocess, json
import os


def check(db,code=0):
    for op in ['status','sleep-status']:
        out=[]
        for exe in [os.environ['ORACLE'], ROOT/'cortex-bin']:
            p=subprocess.run([exe,'--db',db,op,'--json'],capture_output=True,timeout=5,
                             env={'HOME':str(db.parent),'PATH':''})
            assert p.returncode==code,(op,p.returncode,p.stdout,p.stderr)
            obj=json.loads(p.stdout)
            if code:
                assert obj.pop('note').startswith('unreadable:')
                if op=='status':
                    assert obj['health'].pop('note').startswith('unreadable:')
                    assert not obj['health']['readable']
            out.append(obj)
        assert out[0]==out[1],out


with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    # Exercise the literal schema committed with the Rust subprocess tests,
    # not just a full Python database with extra optional tables.
    import sqlite3
    contract=(Path(os.environ['CORTEX_SRC'])/'rust/crates/cortex-cli/tests/json_contract.rs').read_text()
    fixture=Path(tmp)/'contract.db'
    conn=sqlite3.connect(fixture)
    fixture.chmod(0o600)
    for name in ('REQUIRED_SQL','FTS_SQL'):
        conn.executescript(contract.split('const '+name+': &str = "',1)[1].split('";',1)[0])
    conn.execute("insert into meta values('schema_version','34')")
    conn.execute("insert into memories(id,content,created_at) values('dock','Blue harbor lantern','2025-01-01')")
    conn.execute("insert into memory_fts values('dock','Blue harbor lantern')")
    conn.commit()
    before=conn.execute('pragma data_version').fetchone()[0]
    check(fixture)
    results=[]
    for binary in (os.environ['ORACLE'], ROOT/'cortex-bin'):
        results.append(json.loads(subprocess.check_output([binary,'--db',fixture,'recall','lantern','--json'],
                                  env={'HOME':tmp,'PATH':''},timeout=5)))
    assert results[0]==results[1] and results[0]['count']==1
    assert before==conn.execute('pragma data_version').fetchone()[0]
    conn.close()
    db=Path(tmp)/'headless.db'
    check(db,3)
    assert not db.exists()
    bad=db.with_suffix('.bad')
    bad.write_bytes(b'invalid sqlite fixture'*400)
    bad.chmod(0o600)
    check(bad,3)
    s=Store(db)
    db.chmod(0o600)
    try:
        check(db)
        uid=add(s,'The first step is to sort the blue tiles.')
        other=add(s,'Keep spare green tiles beside the door.')
        c=s._conn
        c.execute("UPDATE memories SET kind='procedure' WHERE id=?",(uid,))
        c.execute("UPDATE memories SET state='cold' WHERE id=?",(other,))
        c.execute("INSERT INTO sleep_runs(run_id,mode,status,cutoff_at,started_at) VALUES('a','shadow','running','2020-01-01','2020-01-02')")
        c.commit()
        check(db)
        s.log_access(uid,'retrieved')
        c.execute("INSERT INTO usage_records(usage_id,task_id,memory_id,outcome,created_at) VALUES('u','t',?,'validated',datetime('now'))",(uid,))
        c.execute('CREATE TABLE IF NOT EXISTS procedure_outcomes(procedure_id TEXT)')
        c.execute('INSERT INTO procedure_outcomes(procedure_id) VALUES(?)',(uid,))
        c.execute("UPDATE sleep_runs SET status='completed',completed_at='2020-01-03',applied_changes=2")
        c.commit()
        check(db)
        print('Rust status + sleep-status: empty, ungraded, measured, running and finished; missing/corrupt exit 3')
    finally:
        s.close()
