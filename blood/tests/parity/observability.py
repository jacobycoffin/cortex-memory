"""Pinned, disposable, offline tests for the v1 observability boundary."""
import sqlite3
import runpy
from lifecycle import fixture, module
from reader import ROOT, read, subprocess, json


with fixture() as (store, db, c):
    env = dict(PATH='', HOME=str(db.parent), CORTEX_BLOOD_WRITES='yes',
               CORTEX_BLOOD_CHANNEL='blue', CORTEX_BLOOD_SESSION='fixture')
    def run(*args, reject=False, **changes):
        proc = subprocess.run([ROOT/'cortex-bin', *args], env={**env, **changes},
                              text=True, capture_output=True, timeout=10)
        assert proc.returncode == int(reject) and not proc.stderr, (args[0], proc.returncode, proc.stderr)
        if reject:
            assert not proc.stdout
            return
        return json.loads(proc.stdout)

    def batch(op, arg='', **options):
        return run('--batch', db, op, arg, '120', **options)

    def report(op, arg=''):
        row, = read(db, 'observe-'+op, arg)
        assert row.pop('version') == 1
        return row

    def health():
        expected = module('health').report(store)
        actual = report('health')
        assert actual['verdict'] == expected['verdict']
        assert {v['name']:v['status'] for v in actual['checks']} == {
            v['name']:v['status'] for v in expected['checks']}, actual

    health()
    summary=runpy.run_path(str(ROOT.parent/'scripts/cortex_trace_report.py'))
    records=[dict(phase=key,duration_ms=i,session_id='private',counts={'private':4})
             for key in summary['DEFAULT_BUDGETS_MS'] for i in [1,2,3,250,251,500,60001]]
    expected=summary['summarize'](records,summary['DEFAULT_BUDGETS_MS'])
    actual=report('phases',json.dumps(records+[None,{'phase':'private','duration_ms':12}]))
    assert actual['skipped']==2 and actual['phases']==expected['phases']
    assert actual['breaches']==[{k:v for k,v in b.items() if k in ('phase','duration_ms','budget_ms')} for b in expected['breaches']]
    assert 'private' not in json.dumps(actual)
    assert report('events')['events']==0
    assert report('timing') == module('recall_timing').stage_percentiles(store).as_dict()
    assert batch('activity')['gap'] == 'no_history'
    assert report('receipts')['turns'] == 0
    assert read(db,'observe-turn','missing') == []
    bodies = ['The cedar workshop uses a violet lantern.',
              'The cedar workshop has a ceramic roof.',
              'A cedar tree shades the workshop courtyard.']
    ids = [store.add_memory(text,source_type='benchmark',source_category='TOOL_VERIFIED',
            approval_state='operator_approved',storage_policy='explicit')[0] for text in bodies]
    q = 'cedar workshop'
    run('--provider','cortex',db,q)
    activity = batch('activity')
    assert activity['events'][0]['gap'] == 'downstream_unknown',activity
    assert activity['events'][0]['rendered'] is None
    assert batch('activity',CORTEX_BLOOD_SESSION='other')['events'] == []
    assert batch('activity',CORTEX_BLOOD_CHANNEL='other')['events'] == []
    batch('activity',CORTEX_BLOOD_WRITES='',reject=True)
    assert not c.execute("select count(*) from sqlite_schema where name='recall_replay'").fetchone()[0]
    turn = batch('begin',q,CORTEX_BLOOD_REPLAY='yes')
    task = turn['task_id']
    used = turn['rendered'][0]
    assert turn['dropped']
    replay = module('recall_replay')
    assert replay.verify(store,task,turn['context'])
    assert replay.load(store,task)['memory_ids'] == turn['rendered']
    assert read(db,'replay',task) == turn['context']
    ranked = module('recall_events').events(store,task)
    detail = module('recall_explain').load_breakdown(store,task)
    assert len(ranked) == len(detail) == len(turn['rendered'] + turn['dropped'])
    assert all(x.rank == y['rank'] and x.memory_id == y['memory_id'] and
               round(x.score,6) == y['score'] and 'lexical' in y['components']
               for x,y in zip(ranked,detail))
    for sql in ('update recall_events set score=0','delete from recall_events'):
        try:
            with c:
                c.execute(sql)
        except sqlite3.IntegrityError as e:
            assert 'immutable' in str(e)
        else:
            raise AssertionError(sql)
    pending = report('turn',task)
    assert pending['outcome']=='pending' and all(i['used'] is None for i in pending['candidates'])
    assert all(i['source']=='TOOL_VERIFIED' and i['scope']=='standalone' and i['confidence'] is not None for i in pending['candidates'])
    packet = json.dumps([task,bodies[ids.index(used)]])
    batch('receipt',packet,reject=True,CORTEX_BLOOD_SESSION='other')
    receipt = batch('receipt',packet)
    assert receipt['used']==1 and receipt['unused']==len(ranked)-1
    assert batch('receipt',packet)==receipt
    batch('receipt',json.dumps([task,'']),reject=True)
    assert module('recall_events').used_in(store,task)=={used}
    assert module('recall_receipt').show(store,task)['used'][0]['memory_id']==used
    events=report('events')
    expected=module('recall_events').summary(store)
    expected.pop('recent_turns')
    candidates=[item for row in c.execute('select candidate_memories_json from memory_traces') for item in json.loads(row[0])]
    assert events.pop('coverage')==module('trace_components').coverage(candidates)
    assert events==expected
    stats=module('recall_receipt').stats(store)
    stats.pop('note')
    assert report('receipts')==stats
    assert batch('finish',json.dumps(dict(task_id=task,used=[used],outcome='corrected')))==[used]
    result=report('turn',task)
    assert result['outcome']=='corrected' and report('effects')['corrected']==1
    assert [i['outcome'] for i in result['candidates'] if i['cited']]==['corrected']
    before=c.total_changes, c.execute('pragma data_version').fetchone()[0]
    activity=batch('activity')
    latest=activity['events'][-1]
    assert latest['selected']==len(ranked) and latest['rendered']==len(turn['rendered'])
    assert latest['reported_used']==1 and latest['slots'][0]['rank']==1
    assert latest['handle']!=batch('activity')['events'][-1]['handle']
    assert set(latest['stage_ms'])=={'fts','scoring','select','render'}
    for private in ids+[q,'violet',task,'blue','fixture']:
        assert private not in json.dumps([activity,result])
    assert before==(c.total_changes,c.execute('pragma data_version').fetchone()[0])
    health()
    # Use deterministic samples for decimal rounding. The observed clock
    # values above may happen to lie exactly on a half-tenth boundary.
    with c:
        c.execute("update recall_runs set prepare_ms=rowid+1,stage_ms_json=json_object('fts',rowid,'render',rowid+1,'selected_count',selected_count)")
    assert report('timing')==module('recall_timing').stage_percentiles(store).as_dict()
    storage=report('storage')
    assert storage['file_bytes']==db.stat().st_size
    assert storage['allocated_bytes']==sum(i['bytes'] for i in storage['tables'])
    assert len(storage['growth'])==4 and [i['days'] for i in storage['projections']]==[30,90,365]
    assert storage['total_bytes']==c.execute('pragma page_size').fetchone()[0]*c.execute('pragma page_count').fetchone()[0]
    assert storage['archiveable']==0
    expected={v.table:v.bytes for v in module('storage_cost').tables(store,limit=500)}
    for row in storage['tables']:
        if row['table']!='other' and expected:
            assert expected[row['table']]==row['bytes']
    with c:
        c.execute("update recall_runs set stage_ms_json='bad',prepare_ms=1300")
        c.execute("update memory_traces set candidate_memories_json=?,outcome='sensitive'",(json.dumps(
            [None,3,{'source':'sensitive','score':'sensitive','reason':'sensitive','components':{'lexical':'sensitive','sensitive':1}}]),))
    health()
    assert 'sensitive' not in json.dumps(report('turn',task))
    assert batch('activity')['events'][-1]['gap']=='missing_timing'
    with c:
        c.execute("update recall_replay set created_at=datetime('now','-31 days')")
        c.execute("update memory_traces set candidate_memories_json='broken'")
    assert report('turn',task)['candidates']==[]
    batch('begin',q,CORTEX_BLOOD_REPLAY='yes',CORTEX_BLOOD_CHANNEL='other')
    assert replay.load(store,task)
    fresh=batch('begin',q,CORTEX_BLOOD_REPLAY='yes')
    assert not replay.load(store,task)
    c.executescript("CREATE TRIGGER late BEFORE INSERT ON recall_events BEGIN SELECT RAISE(ABORT,'late'); END;")
    mark=c.execute('select count(*) from memory_traces').fetchone()[0]
    batch('begin',q,reject=True)
    assert mark==c.execute('select count(*) from memory_traces').fetchone()[0]
    c.executescript('DROP TRIGGER late;')
    subject='cedar'
    def erase(*args):
        return run('--erase',db,subject,*args,CORTEX_RTBF_SALT='synthetic')
    plan=erase()
    assert plan['counts']['recall_replay']>=1
    assert erase('--confirm',subject,plan['preview'])['purged']==plan['counts']
    assert not replay.load(store,fresh['task_id'])
    print('PASS native observations, replay, scoped activity, attribution, privacy, health, storage and erase')

with fixture() as (store, db, c):
    env['HOME']=str(db.parent)
    mid,_=batch('remember','The copper observatory uses a blue telescope.')
    written=batch('write-receipt',json.dumps([mid]))
    assert written['handles']==[module('write_receipts').short_id(mid)]
    batch('write-receipt',json.dumps([mid]),reject=True,CORTEX_BLOOD_CHANNEL='other')
    batch('write-receipt',json.dumps([mid,mid]),reject=True)
    for i in range(15):
        store.add_memory(f'The quartz workshop stores item {i} in locker number {i}.',
                         source_type='benchmark', source_category='TOOL_VERIFIED',
                         approval_state='operator_approved',storage_policy='explicit')
    task=batch('begin','quartz workshop')['task_id']
    raw=json.loads(c.execute('select candidate_memories_json from memory_traces where task_id=?',(task,)).fetchone()[0])
    assert len(raw)>10 and all('components' in item for item in raw[:10])
    for item in raw[10:]:
        if not item['selected']:
            assert item['components_omitted'] and 'components' not in item
            assert len(item['components_dropped_sample'])<=4 and 'semantic' in item['components_graded']
    assert report('events')['coverage']==module('trace_components').coverage(raw)
    with c:
        c.execute("update recall_runs set stage_ms_json=?", (json.dumps({'cache_lookup':0,'private':1}),))
        for i in range(35):
            c.execute("insert into recall_runs(recall_id,mode,requested_limit,token_budget,prepare_ms,stage_ms_json,created_at) values(?,'test',1,120,?,?,datetime('now'))",
                      (str(i),i,json.dumps({'graph':i,'abstained':1,'reranked_count':i})))
        c.execute("""WITH RECURSIVE n(v) AS (VALUES(1) UNION ALL SELECT v+1 FROM n WHERE v<35)
                     INSERT INTO memory_traces(trace_id,task_id,session_id,goal,context_summary,task_type,recall_mode,retrieval_used,retrieval_reason,created_at,updated_at)
                     SELECT v,v,'fixture','private','','general','provider',0,'',datetime('now'),datetime('now') FROM n""")
        c.execute("""INSERT INTO blood_observation_scope SELECT task_id,'blue','fixture',strftime('%Y-%m-%dT%H:%M:%f+00:00','now')
                     FROM memory_traces WHERE goal='private'""")
    assert report('timing')==module('recall_timing').stage_percentiles(store).as_dict()
    history=batch('activity')
    assert len(history['events'])==32 and history['gap']=='truncated'
    assert all(e['gap']=='missing_trace' for e in history['events'])
    assert 'private' not in json.dumps(history)
    with c:
        c.execute("update blood_observation_scope set stamp=datetime('now','-1 day')")
    assert batch('activity')['gap']=='no_recent_activity'
    print('PASS bounded telemetry, write handles, compaction, phase budgets and cache exclusion')
