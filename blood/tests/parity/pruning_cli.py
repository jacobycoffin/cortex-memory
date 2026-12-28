"""Public decision and reversal command outputs, statuses, effects and idempotency."""
from lifecycle import fixture,call,add,module,ROOT,subprocess,json
from unittest.mock import patch
import contextlib,io,sys,sqlite3

with fixture() as (s,db,c):
    cli=module('cli')
    ids=[add(s,f'The pavilion houses blue lens number {i} in a steel cabinet.') for i in range(6)]
    with c:
        c.execute("update memories set approval_state='operator_approved',created_at='2001-01-01', updated_at='2001-01-01', importance=0.1, confidence=0.3")
    s.set_state(ids[1],'cold')
    with c:c.execute("update memories set updated_at='2001-01-01'")
    actions=['cool','archive','keep','quarantine','archive','archive']
    decisions=[call(db,'propose-'+action,uid)[0]['decision_id'] for action,uid in zip(actions,ids)]
    call(db,'hold',ids[4])
    oracle=db.parent/'oracle.db'
    ref=sqlite3.connect(oracle)
    c.backup(ref)
    def compare():
        for sql in ['select id,state,pinned,protected from memories order by id',
                    'select decision_id,status,result_state,applied_at is not null,reversed_at is not null from adaptive_pruning_decisions order by decision_id',
                    'select run_id,judgment_count,applied_count from adaptive_pruning_runs order by run_id',
                    'select memory_id,from_state,to_state,reason from lifecycle_events order by event_id',
                    'select memory_id,state,reason,system_to is null from memory_versions order by rowid']:
            got=[tuple(r) for r in c.execute(sql)]
            want=ref.execute(sql).fetchall()
            assert got==want,(sql,got[-1:],want[-1:])
    def pair(op,uid):
        out=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory','--db',str(oracle),op,uid]),contextlib.redirect_stdout(out):
            rc=cli.main()
        p=subprocess.run([ROOT/'cortex-bin','--db',db,op,uid],capture_output=True,env=dict(HOME=str(db.parent),PATH=''),timeout=8)
        assert rc==p.returncode==0,(op,rc,p.returncode)
        got=json.loads(p.stdout);want=json.loads(out.getvalue())
        assert got==want,(op,got,want)
        compare()
        return got
    compare()
    with c:
        c.execute("create trigger drift after insert on lifecycle_events begin update memories set state='active' where id=new.memory_id; end")
    before=c.serialize()
    result=subprocess.run([ROOT/'cortex-bin','--db',db,'apply-pruning',decisions[0]],capture_output=True,env=dict(HOME=str(db.parent),PATH=''),timeout=8)
    assert result.returncode==2 and not result.stdout and c.serialize()==before
    with c:c.execute('drop trigger drift')
    for decision in decisions:
        result=pair('apply-pruning',decision)
        assert pair('undo-pruning',decision)['restored']==(result['status']=='applied')
        assert not pair('undo-pruning',decision)['restored']
    pair('undo-pruning','absent')
    pair('undo-consolidation','absent')
    ref.close()
    print('paired public pruning, holds, repeated and missing reversals, full status and history projections passed')
