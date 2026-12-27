"""Re-run edge-free turns without attributing drift to an intervention."""
from lifecycle import fixture,module,json,subprocess
from reader import Path,read
import sqlite3,sys,os

with fixture() as (s,db,c):
    demo,replay=module('lesson_demo'),module('recall_replay')
    scripts=Path(os.environ['CORTEX_SRC'])/'scripts'
    def check():
        before=c.serialize()
        got,=read(db,'lesson-drift')
        assert before==c.serialize()
        items=demo.demonstrations(s,only_changed=False)
        assert got==dict(basis='drift',turns=len(items),changed=sum(x.changed for x in items),now_empty=sum(bool(x.before) and not x.after for x in items)),got
        copy=db.parent/'separate.db'
        writer=sqlite3.connect(copy)
        c.backup(writer)
        writer.close()
        lines=subprocess.check_output([sys.executable,'-B',scripts/'lesson_demo.py','--db',copy],text=True,timeout=15).splitlines()
        assert lines[0]=='{turns} recorded turns, {changed} answer differently (drift)'.format(**got)
        return got
    def add(text):
        mid,fresh=s.add_memory(text,source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')
        assert fresh
        return mid
    def turn(task,query):
        with c:c.execute("INSERT INTO recall_runs(recall_id,task_id,query,mode,requested_limit,token_budget,created_at) VALUES(?,?,?,'lookup',6,700,'2026')",(task,task,query))
    assert check()['turns']==0
    mid=add('The station uses a violet lantern.')
    turn('initial','violet lantern')
    with c:assert replay.record(s,'initial','fixture',memory_ids=[mid])
    assert check()['turns']==1
    added=add('A violet lantern marks the dock.')
    assert check()['changed']==1
    for task,query,ids in [('one','violet lantern',[added,mid]),('two','zzzznonexistent',[mid])]:
        turn(task,query)
        with c:c.execute("""INSERT INTO memory_traces(trace_id,task_id,goal,context_summary,task_type,recall_mode,retrieval_reason,
            created_at,updated_at,selected_memory_ids_json) VALUES(?,?,'','','','','','2026','2026',?)""",(task,task,json.dumps(ids)))
    assert check()==dict(turns=2,changed=0,basis='drift',now_empty=1)
    with c:c.execute("UPDATE memory_traces SET session_id='private'")
    read(db,'lesson-drift',reject=True)
    with c:c.execute("UPDATE memory_traces SET session_id=''")
    assert s.add_edge(mid,added,'related',evidence_type='manual',explanation='fixture')
    read(db,'rank-seeds','violet',6,700,reject=True)
    read(db,'lesson-drift',reject=True)
    print('Trace priority, replay fallback, arrival and empty selection; script confirms drift, not causation')
