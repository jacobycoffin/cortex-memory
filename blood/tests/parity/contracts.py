"""Positive fixture gates and negative controls for prerequisites absent at 2e4d05c."""
from reader import ROOT, Path, add, read, isolate, tempfile, subprocess, _cortex_modules

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'fixture.db'
    store = isolate(home)(db)
    db.chmod(0o600)
    from _cortex_bench_src.tooling import ToolWorkflow

    from dataclasses import asdict
    import json
    native = Path(home)/'operator.db'
    isolate(home)(native).close()
    native.chmod(0o600)
    import sqlite3
    def record(row, code=0):
        doc=asdict(row)
        uid=doc.pop('workflow_id')
        p=subprocess.run([ROOT/'cortex-bin','--write-db',native,'workflow',uid,json.dumps(doc)],
                         env={'HOME':home,'PATH':''},capture_output=True,text=True,timeout=8)
        assert p.returncode == code,(p.returncode,p.stdout,p.stderr)
        return p.stdout
    def compare(fingerprint,task_type='shell'):
        expected=store.tool_workflow_guidance(task_type,fingerprint)
        actual=read(native,'tool-workflow-stats',json.dumps([task_type,fingerprint]))
        for rows in (actual,expected):
            for item in rows:
                item.pop('updated_at')
                item['steps_json']=json.loads(item['steps_json'])
        assert actual==expected,(actual,expected)
        return actual
    steps=({'tool':'inspect'}, {'tool':'assemble'})
    for i, task in enumerate(('assemble a lantern', 'assemble a lantern', 'assemble a torch')):
        row = ToolWorkflow(str(i), 'one' if i < 2 else 'two', 'shell', 'assemble', task,
                           'pair', steps, True, None)
        created, stats = store.record_tool_workflow(row)
        assert created and stats['distinct_tasks'] == (1 if i < 2 else 2)
        assert record(row)==record(row)=='OK\n'
        assert bool(compare('assemble')) == (i == 2)
    for j, ok in enumerate((True,False)):
        for i, context in enumerate(('inspect lantern','inspect torch')):
            row=ToolWorkflow(f'same-{j}-{i}','only','shell',f'check{j}|read',context,
                             f'check{j}',({'tool':'inspect','success':ok},),ok,None if ok else 'timeout')
            assert store.record_tool_workflow(row)[0]
            assert record(row)=='OK\n'
        hits=compare(f'check{j}')
        assert len(hits)==1 and hits[0]['success_count']==(2 if ok else 0)
    assert len(compare('general'))==3 and compare('other')==[]
    assert len(compare('read|assemble'))==3
    # Generate both failures from the pinned execution-to-workflow path.
    from _cortex_bench_src.tooling import ToolExecution, build_tool_workflow
    for room in (1,2):
        context=f'build a lantern in room {room}'
        row=build_tool_workflow([ToolExecution(f'run-{room}-{n}', 'one-session','shell',context,
              tool,('path',),n==0,None if n==0 else 'timeout','',n)
              for n,tool in enumerate(('inspect','assemble'))])
        assert row.task_type=='general' and not row.success
        assert store.record_tool_workflow(row)[0] and record(row)=='OK\n'
        hits=compare(row.task_fingerprint,row.task_type)
        assert len(hits)==room-1
    assert hits[0]['failure_count']==2 and hits[0]['success_count']==0
    from dataclasses import replace
    with sqlite3.connect(native) as c:
        c.execute("create trigger rollback_stats before update on tool_workflow_stats begin select raise(abort,'stop'); end")
        c.commit()
        assert record(replace(row,workflow_id='retry'),1)==''
        assert c.execute('select count(*) from tool_workflows').fetchone()==(9,)
        sample='sk'+'-'+'q'*32
        assert record(replace(row,workflow_id='secret-test',task_context='safe '+sample),1)=='REFUSED\n'
        assert c.execute('select count from secret_refusals').fetchone()==(1,)
        assert c.execute('select count(*) from tool_workflows').fetchone()==(9,)
    c.close()
    print('P-REL-03 operator stats and guidance match; Python also returns same-session and all-failed chains')

    def advice(fp, kind='shell'):
        return read(native,'tool-workflow-guidance',json.dumps([kind,fp]))
    assert not advice(row.task_fingerprint,row.task_type)
    assert [h['workflow_key'] for h in advice('general')]==['pair']
    with sqlite3.connect(native) as c:
        c.execute('drop trigger rollback_stats')
    def attempt(n,sid,task,ok=True,tool='inspect'):
        trial=ToolWorkflow(f'trial-{n}',sid,'shell','trial',task,'chain',
                           ({'tool':tool,'success':ok},),ok,None if ok else 'timeout')
        if not sid.strip() or not task.strip():
            assert record(trial,1)==''
        else:
            assert record(trial)=='OK\n'
    for n,case in enumerate([('a','first'),('b',' FIRST '),('a','second',False),
                             (' ','second'),('b',' '),('b','second',True,'other')]):
        attempt(n,*case)
        assert not advice('trial')
    attempt(6,'a','second')  # pair with session b, not the first row
    attempt(7,'c','third',False)
    hit,=advice('trial')
    assert json.loads(hit['steps_json'])==[{'tool':'inspect','success':True}]
    assert hit['failure_count']==2
    print('P-REL-03 advice requires independent wins; latest failure cannot supply steps')

    conn = store._conn
    for tail in ('silver lantern near harbor', 'copper compass by glacier',
                 'yellow lamp beside forest', 'brass bell under oak'):
        uid = add(store, 'Orchid station uses a '+tail+'.')
        conn.execute("update memories set subject='orchid',predicate='uses' where id=?", (uid,))
        conn.commit()
    # Distinct records, equivalent normalized words, outside the capped family.
    pair = {add(store, 'Orchid map is inside the green drawer.'),
            add(store, 'Orchid map is inside the green drawer!')}
    conn.commit()
    retriever = _cortex_modules()[1](store, semantic_weight=0.0, semantic_pool=1,
                                    semantic_model_id=None, semantic_floor=0.0)
    retriever.density_budget_enabled = False
    for query in ('orchid station uses', 'orchid map green drawer'):
        native = read(db, 'rank', query, 10, 1000)
        oracle = retriever.search(query, limit=10, token_budget=1000, graph_depth=0)
        ids = [h.memory['id'] for h in oracle]
        assert [r['id'] for r in native] == ids, (native, ids)
        assert len(set(ids) - pair) <= 2 and len(pair.intersection(ids)) <= 1
        if 'station' in query:
            assert len(set(ids) - pair) == 2
        else:
            assert len(pair.intersection(ids)) == 1
    assert not conn.execute('select count(*) from edges').fetchone()[0]
    conn.execute("update memories set subject=null,predicate=null")
    conn.commit()
    ids = [r['id'] for r in read(db, 'rank', 'orchid map green drawer', 10, 1000)]
    assert len(pair.intersection(ids)) == 1
    print('P-RET-05 paired typed family cap and normalized deduplication passed')
    store.close()
