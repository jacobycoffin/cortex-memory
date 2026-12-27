"""Pinned CortexHarnessAdapter before_turn and RecallBatch.finish against native CLI."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    from _cortex_bench_src import harness, constraints
    db = Path(home)/'native.db'
    native = Store(db)
    db.chmod(0o600)
    c = native._conn
    env = dict(HOME=home,PATH='',CORTEX_BLOOD_WRITES='yes',CORTEX_BLOOD_CHANNEL='blue',CORTEX_BLOOD_SESSION='test')
    def call(*args,fail=False,**changes):
        p = subprocess.run([ROOT/'cortex-bin',*args],env={**env,**changes},capture_output=True,timeout=10)
        assert p.returncode==int(fail) and not p.stderr,(args,p.returncode,p.stderr)
        if fail:
            assert not p.stdout
            return
        return json.loads(p.stdout)
    assert call('harness-contract')==harness.harness_contract_manifest()
    for opts in [('--tool-name=second',),('--tool-name','first','--tool-name=second')]:
        assert call('harness-contract',*opts)==harness.harness_contract_manifest(tool_name='second')
    def add(body):
        return native.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',
            approval_state='operator_approved',storage_policy='explicit')[0]
    first = add('The cedar workshop uses a violet lantern.')
    second = add('The cedar workshop has a ceramic roof.')
    third = add('A cedar tree shades the workshop courtyard.')
    rule = 'Never close the garden gate.'
    constraints.promote(native,add(rule),rule)
    oracle = harness.CortexHarnessAdapter(Path(home)/'reference.db',token_budget=120)
    ref = oracle.memory.store._conn
    c.backup(ref)
    def begin(q):
        turn = oracle.before_turn(q,session_id='test')
        reply = call('--batch',db,'begin',q,'120')
        assert reply['context']==turn.context,(reply['context'],turn.context)
        if turn.batch:
            assert reply['rendered']==turn.batch.rendered_memory_ids
            assert reply['dropped']==turn.batch.dropped_memory_ids
            assert turn.batch.context_tokens()<=120
        return reply,turn
    assert not begin('hello')[0]['task_id']
    def snapshot(conn):
        return [[tuple(row) for row in conn.execute(sql)] for sql in (
            'SELECT memory_id,used,attribution,outcome,selected FROM usage_records ORDER BY rowid',
            'SELECT id,selected_count,helpful_count,harmful_count,false_positive_count,validated_count FROM memories ORDER BY id',
            'SELECT memory_id,event FROM access_log ORDER BY id',
            'SELECT event_type,memory_id,outcome FROM memory_experience_events ORDER BY rowid',
            'SELECT memory_id,context_key,context_json,selected,used,outcome FROM memory_context_outcomes ORDER BY min(rowid) OVER (PARTITION BY task_id),memory_id',
            'SELECT requested_budget,selected_count,used_count,outcome,rendered_count,rendered_tokens FROM recall_budget_observations ORDER BY rowid')]
    for grade in ('helpful','validated','harmful','corrected'):
        reply,turn = begin('cedar workshop')
        assert reply['rendered'] and reply['dropped']
        task = reply['task_id']
        used = reply['rendered'][:1]
        def finish(ids,fail=False,**kw):
            return call('--batch',db,'finish',json.dumps(dict(task_id=task,used=ids,outcome=grade)),fail=fail,**kw)
        before = snapshot(c)
        finish(reply['dropped'],True)
        finish(used,True,CORTEX_BLOOD_CHANNEL='amber')
        finish(used,True,CORTEX_BLOOD_SESSION='other')
        c.executescript("CREATE TRIGGER late BEFORE INSERT ON access_log BEGIN SELECT RAISE(ABORT,'late'); END;")
        finish(used,True)
        c.executescript('DROP TRIGGER late;')
        assert before==snapshot(c)
        assert finish(used)==turn.finish(used,outcome=grade)==used

        finish(used,True)
        for a,b in zip(snapshot(c),snapshot(ref),strict=True):
            assert a==b,(a,b)
        def details(con):
            trace=dict(con.execute('select * from memory_traces order by rowid desc limit 1').fetchone())
            tid=trace['task_id']
            assert trace['outcome']==grade
            return ([json.loads(trace[key+'_json']) for key in ('selected_memory_ids','rejected_memory_ids','influence','evaluations','memory_actions')],
                    [tuple(row) for row in con.execute('select memory_id,outcome,round(raw_probability,5),decision,applied from metacognitive_predictions where task_id=? order by memory_id',(tid,))],
                    [tuple(row) for row in con.execute('select event_type from memory_trace_events where task_id=? order by sequence_id',(tid,))])
        assert details(ref)==details(c),(details(ref),details(c))
        def render_event(con):
            return json.loads(con.execute("select payload_json from memory_trace_events where event_type='render_decision' order by sequence_id desc limit 1").fetchone()[0])
        assert render_event(ref)==render_event(c)
    reply,turn=begin('zirconium marzipan')
    assert reply['task_id'] and not reply['rendered']
    packet=json.dumps(dict(task_id=reply['task_id'],used=[],outcome='helpful'))
    call('--batch',db,'finish',packet,fail=True,CORTEX_BLOOD_CHANNEL='red')
    assert call('--batch',db,'finish',packet)==turn.finish([],outcome='helpful')==[]
    call('--batch',db,'finish',packet,fail=True)
    for con in (ref,c):
        assert tuple(con.execute('select abstained,candidate_count,rendered_tokens from recall_runs order by rowid desc limit 1').fetchone())==(1,0,0)
        assert tuple(con.execute('select retrieval_used,outcome from memory_traces order by rowid desc limit 1').fetchone())==(0,'helpful')
    assert not c.execute('SELECT 1 FROM access_log WHERE blood_channel IS NOT ? OR session_id IS NOT ?',('blue','test')).fetchone()
    reply = call('--batch',db,'begin','cedar workshop','120')
    task = reply['task_id']
    with c:
        c.execute("UPDATE memory_recall_memberships SET revoked_at=datetime('now') WHERE memory_id=?",(reply['rendered'][0],))
    finish(reply['rendered'][:1],True)
    before = snapshot(c)
    call('--batch',db,'begin','sk-'+'a'*40,fail=True)
    call('--batch',db,'begin','cedar workshop',fail=True,CORTEX_BLOOD_WRITES='no')
    assert snapshot(c)==before
    # Filtering an already clipped rule could leak a secret prefix or context.
    unsafe='Never display the amber signal '+('x'*60)+' password='+'a'*40
    with c:c.execute('update memories set content=? where content=?',(unsafe,rule))
    assert 'amber signal' not in call('--batch',db,'begin','hello','120')['context']
    from reader import read
    read(db,'preamble','900',reject=True)
    native.close()
    oracle.memory.close()
    print('contract, bounded context and constraints, dropped IDs, four outcomes, channel/session, retry, rollback and replay passed')
