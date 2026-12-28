"""Synthetic operator decisions only. No provider answers or transports."""
from lifecycle import fixture, call, add, ROOT, subprocess, json

with fixture() as (s, db, c):
    a, b, d = [add(s, f'The pavilion houses blue lens number {i} in a steel cabinet.') for i in range(3)]
    with c:
        c.execute("update memories set approval_state='operator_approved',created_at='2001-01-01', updated_at='2001-01-01', importance=.1, confidence=.3")
        c.executemany("insert into edges values(?,?,'related',.3,1,'2000','2001')", [(a,b),(d,a)])
    def public(op, uid, fail=False):
        r = subprocess.run([ROOT/'cortex-bin','--db',db,op+'-pruning',uid],capture_output=True,
                           env=dict(HOME=str(db.parent),PATH=''),timeout=8)
        assert r.returncode == (2 if fail else 0), (op,r.returncode)
        if not fail:
            return json.loads(r.stdout)
    key = call(db, 'propose-orphan_strand', a)[0]['decision_id']
    ref = type(s)(db.parent/'other.db')
    c.backup(ref._conn)
    assert public('apply',key) == ref.apply_adaptive_pruning(key)
    assert c.execute('select count(*) from edges').fetchone()[0] == 0
    def compare():
        for sql in ('select id,state,stranded,stranded_reason from memories order by id',
                    'select * from edges order by src_id',
                    'select status,prior_state,reason from memory_strands',
                    'select memory_id,reason,state from memory_versions order by rowid',
                    'select memory_id,score,restored from pruning_regret'):
            assert list(map(tuple,c.execute(sql))) == list(map(tuple,ref._conn.execute(sql))), sql
    compare()
    snapshot = c.execute('select edge_snapshot_json from memory_strands').fetchone()[0]
    assert json.loads(snapshot)==json.loads(ref._conn.execute('select edge_snapshot_json from memory_strands').fetchone()[0])
    with c:
        c.execute("update memory_strands set edge_snapshot_json='[]'")
    public('undo',key,True)
    with c:
        c.execute('update memory_strands set edge_snapshot_json=?',(snapshot,))
    for con in (c,ref._conn):
        with con:
            con.execute("insert into edges values(?,?,'related',.8,2,'2002','2003')",(d,a))
    assert public('undo',key)==ref.undo_adaptive_pruning(key)
    compare()
    with c:
        c.execute("update memories set updated_at='2001-01-01'")
    key = call(db,'propose-orphan_strand',a)[0]['decision_id']
    c.backup(ref._conn)
    assert public('apply',key)==ref.apply_adaptive_pruning(key)
    for restore in (False,True):
        call(db,'regret-restore' if restore else 'regret',json.dumps(dict(memory_id=a,score=1.3)))
        assert ref.record_pruning_regret(a,query='',score=1.3,restore=restore)
        compare()
    call(db,'regret-restore',json.dumps(dict(memory_id=a,score=.2)),reject=True)
    ref.close()
    print('PASS: strand snapshots, conflict refusal, newer edges, undo and regret')
