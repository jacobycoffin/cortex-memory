"""Separate retrieved count from trust, corroboration and judged outcomes."""
import math
from reader import add, Path, tempfile, isolate, read
from refusal import invoke
with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src import outcomes, stability, trust_score, source_weight
    db=Path(tmp)/'belief.db'
    s=Store(db)
    ref=Store(Path(tmp)/'oracle.db')
    db.chmod(0o600)
    c=s._conn
    uid=add(s,'The compass has a bronze dial.')
    other=add(s,'The telescope is in the cupboard.')
    key=add(ref,'The compass has a bronze dial.')
    def check():
        target=outcomes.track_record(ref,key).as_dict()
        target['memory_id']=uid
        assert read(db,'outcomes',uid)==[target]
        assert read(db,'outcomes',other)[0]['judged']==0
    check()
    for index,verdict in enumerate(('success','neutral','failure','failure','success','success','success','success')):
        task='t'+str(index if index!=4 else 2)
        assert outcomes.record(ref,key,task,verdict)['recorded']
        invoke('--write-db',db,'outcome',uid,task+':'+verdict)
        check()
    assert c.execute('select count(*) from memory_outcomes').fetchone()[0]==7
    invoke('--write-db',db,'outcome',uid,'other:invalid',code=1)
    invoke('--write-db',db,'outcome','missing','other:success',code=1)
    for i,category in enumerate(source_weight.AUTHORITY):
        c.execute("""update memories set source_category=?,used_count=?,confirmed_count=?,
            harmful_count=?,correction_count=?,confidence=0.95,updated_at='2099-01-01' where id=?""",
            (category,i,i%5,i%3,i%2,uid))
        c.commit()
        row=dict(c.execute('select * from memories where id=?',(uid,)).fetchone())
        actual,=read(db,'belief',uid)
        target=trust_score.score(row,evidence=0)
        assert math.isclose(target.score,actual['score'],abs_tol=1e-10),(category,target,actual)
        assert target.ceiling==actual['authority'] and target.capped==actual['capped']
        assert target.as_dict()['parts']==actual['parts']
        weighted=source_weight.apply(row['confidence'],category,source_type=row['source_type'])
        assert weighted.ceiling==actual['source_ceiling'] and weighted.confidence==actual['weighted_confidence']
        assert math.isclose(stability.stability(row),actual['stability'],abs_tol=1e-10)
        s.log_access(uid,'retrieved')
        assert read(db,'belief',uid)==[actual]
    s.close()
    ref.close()
    print('judged task replacement, no bystander changes, source ceilings, trust, stability and inert retrieval passed')
