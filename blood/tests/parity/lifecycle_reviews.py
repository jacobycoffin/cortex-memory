"""Review dates and due commitments are separate from automatic retention."""
from datetime import datetime
from lifecycle import fixture, call, add, module

with fixture() as (s,db,c):
    a,b,d = [add(s,t) for t in ('The dock has two red lights.', 'The ferry has a bronze bell.',
                               'Inspect the copper bridge after the next tide.')]
    with c:
        c.execute("update memories set kind='procedure' where id=?",(a,))
        c.execute("update memories set kind='episode' where id=?",(b,))
        c.execute("update memories set kind='prospective',pinned=1,protected=1 where id=?",(d,))
        c.execute("insert into prospective_items(memory_id,due_at,created_at,updated_at) values(?,'2020-01-01','2000','2000')",(d,))
    for uid,kind in ((a,'procedure'),(b,'episode'),(d,'prospective')):
        row,=call(db,'expiry-assign',uid)
        exp=module('expiry_classes')
        assert row['expiry_class']==exp.classify(kind)
        stamp=c.execute("select created_at from memory_expiry where memory_id=?",(uid,)).fetchone()[0]
        due=exp.review_date(row['expiry_class'],at=datetime.fromisoformat(stamp).replace(microsecond=0))
        assert row['review_after']==(due and due.isoformat())
        call(db,'expiry-review',uid)
        assert call(db,'expiry-undo',uid)==[row]
        assert call(db,'expiry-undo',uid)==[]
        call(db,'expiry-undo',uid,reject=True)
    call(db,'commitment-done',a,reject=True)
    for op,status in (('commitment-done','completed'),('commitment-abandon','abandoned')):
        assert call(db,'due')[0]['memory_id']==d
        assert call(db,op,d)==[dict(memory_id=d,status=status,due_at='2020-01-01')]
        assert call(db,'due')==[]
        assert call(db,'commitment-reopen',d)[0]['status']=='open'
    with c:
        c.execute("update memories set state='tombstoned' where id=?",(d,))
    call(db,'commitment-reopen',d,reject=True)
    assert not call(db,'due')
    print('PASS: assignment, acknowledgment, expiry undo, commitment completion, abandonment and guarded reopen')
