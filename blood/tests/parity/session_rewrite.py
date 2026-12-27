"""Compare session rewrite and isolate native history by current visibility."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add

with tempfile.TemporaryDirectory() as home:
    db=Path(home)/'session.db'
    store=isolate(home)(db);db.chmod(0o600)
    from _cortex_bench_src import rewrite
    c=store._conn
    mid=add(store,'The amber workshop uses a ceramic lathe.')
    env=dict(HOME=home,PATH='',CORTEX_BLOOD_SESSION='lab',CORTEX_BLOOD_CHANNEL='blue',CORTEX_BLOOD_WRITES='yes')
    def run(query,op='rewrite',**extra):
        return json.loads(subprocess.check_output([ROOT/'cortex-bin','--batch',db,op,query],env={**env,**extra},timeout=8))
    q='which one'
    assert run(q)==q
    c.execute('alter table access_log add column blood_channel text')
    def log(text,channel='blue',session='lab'):
        with c:c.execute("insert into access_log(memory_id,query,event,session_id,blood_channel,created_at) values(?,?,'retrieved',?,?,datetime('now',printf('+%d seconds',(select count(*) from access_log))))",(mid,text,session,channel))
    log('amber workshop lathe copper furnace hinge bronze lantern')
    assert run(q)==q
    with c:
        c.execute("UPDATE memories SET approval_state='operator_approved' WHERE id=?",(mid,))
        c.execute('DELETE FROM access_log')
    for text in ['amber workshop lathe copper furnace hinge bronze lantern','workshop amber plate','amber turbine workshop']:
        log(text)
        turns=rewrite.recent_queries(store,'lab')
        for query in [q,'the amber one','do   that','can you describe this ceramic lathe']:
            assert run(query)==rewrite.rewrite(query,turns)[0],(query,run(query),turns)
    expected=run(q)
    log('private violet',None);log('foreign violet','red');log('another violet','blue','other')
    assert run(q)==expected and run(q,CORTEX_BLOOD_CHANNEL='green')==q
    assert run(q,CORTEX_BLOOD_SESSION='different')==q
    with c:c.execute('update memory_recall_memberships set revoked_at=created_at where memory_id=?',(mid,))
    assert run(q)==q
    with c:c.execute('update memory_recall_memberships set revoked_at=null where memory_id=?',(mid,))
    follow='compare options'
    result=run(follow,'begin',CORTEX_BLOOD_REWRITE='yes')
    assert mid in result['rendered'],result
    assert c.execute('select query from usage_records where task_id=?',(result['task_id'],)).fetchone()[0]==follow
    print('Rewrite: recent terms, fallback, cap, standalone, channel and session, revocation and original query passed')
