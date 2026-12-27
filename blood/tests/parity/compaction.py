"""Compare plans without compacting, vacuuming, or expanding erasure authority."""
from dataclasses import asdict
import os
import sqlite3
import sys
import subprocess
from reader import Path, isolate, read, add, tempfile

with tempfile.TemporaryDirectory() as home:
    db=Path(home)/'plan.db'
    s=isolate(home)(db)
    db.chmod(0o600)
    conn=s._conn
    from _cortex_bench_src import compaction,storage_cost
    def check():
        before=conn.serialize()
        results=[]
        for include in (False,True):
            expected=compaction.plan(s,include_history=include)
            got,=read(db,'compaction-history' if include else 'compaction-plan')
            assert got==dict(**asdict(expected),rows=expected.rows),(got,expected)
            assert not set(got['counts']) & (compaction.KEEP|compaction.STRUCTURAL)
            results.append(got)
        assert conn.serialize()==before
        return results
    check()
    ids=[add(s,f'The harbor compass points to marker {i}.') for i in range(5)]
    for mid in ids:
        s.log_access(mid,'confirmed',query='harbor compass')
    assert s.add_edge(ids[0],ids[1],'related',evidence_type='manual',explanation='Synthetic edge')
    with conn:
        conn.execute('CREATE TABLE derived_pair(left_id TEXT REFERENCES memories(id),right_id TEXT REFERENCES memories(id))')
        conn.executemany('INSERT INTO derived_pair VALUES (?,?)',[(ids[0],ids[1]),(ids[1],ids[4]),(ids[4],ids[3])])
        for mid,state in zip(ids,['archived','suppressed','tombstoned','cold','active'],strict=True):
            conn.execute('UPDATE memories SET state=? WHERE id=?',(state,mid))
    normal,history=check()
    assert normal['counts']['derived_pair']==3 and normal['retired']==3
    assert history['rows']>normal['rows']
    other=Path(home)/'other.db'
    copy=sqlite3.connect(other)
    conn.backup(copy)
    copy.close()
    out=subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/compaction.py','--db',other],text=True)
    assert out.splitlines()[1]==f"3 retired memories hold {normal['rows']} derivative rows (~{storage_cost.human(normal['bytes'])})",out
    assert out.endswith('nothing has changed yet; pass --apply\n')
    with conn:
        conn.execute("UPDATE memories SET state='active'")
    assert check()[0]['rows']==0
    with conn:
        conn.execute('CREATE TABLE "other table"(memory_id TEXT REFERENCES memories(id))')
    read(db,'compaction-plan',reject=True)
    s.close()
    print('Six compaction plans: default/history, FK multiplicity, restored rows, protected tables and script totals')
