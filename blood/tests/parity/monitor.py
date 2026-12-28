"""Differential calibration buckets and shadow-mode evidence gates."""
import json
from reader import Path, add, isolate, read, tempfile


def exercise(store,db):
    conn = store._conn
    mid = add(store,'The sample archive uses cedar boxes.')
    from python_arm import _cortex_modules
    import importlib
    assess = importlib.import_module('_cortex_bench_src.metacognition').assess_retrieval
    retriever = _cortex_modules()[1](store,semantic_weight=0.0)
    retriever.density_budget_enabled = False
    decisions = set()
    for confidence,trust,currentness in [(1.0,1.0,1.0),(0.4,0.4,0.7),(0.1,0.1,0.1)]:
        conn.execute('UPDATE memories SET confidence=?,trust=?,currentness_confidence=? WHERE id=?',
                     (confidence,trust,currentness,mid))
        conn.commit()
        q = 'cedar boxes'
        hits = retriever.search(q,limit=10,token_budget=1000000,graph_depth=0)
        assert len(hits)==1
        expected = [assess(x).as_record() for x in hits]
        before = read(db,'rank',q)
        actual = read(db,'assess',q)
        assert actual==expected,(actual,expected)
        assert [x['id'] for x in before]==[x['id'] for x in read(db,'rank',q)]==[mid]
        decisions.add(actual[0]['decision'])
    # Changed dependencies must be revalidated before scoring, even on an exact match.
    with conn:
        conn.execute('UPDATE memories SET dirty=1 WHERE id=?', (mid,))
    assert read(db,'rank',q)==[] and read(db,'assess',q)==[]
    assert decisions == {'use','verify','abstain'},decisions
    assert read(db,'assess','zzzznonexistent')==[]
    print('shadow assessment records matched: use, verify, abstain; rank unchanged')
    def seed(n,p=0.95,bad=0,used=100,ignore=0):
        conn.execute('DELETE FROM metacognitive_predictions')
        for i in range(n+ignore):
            outcome = 'pending' if i>=n else ('harmful' if i<bad else 'helpful')
            decision = 'use' if i<used else 'verify'
            conn.execute("""INSERT INTO metacognitive_predictions
            (prediction_id,task_id,memory_id,task_type,recall_mode,source_category,
            raw_probability,calibrated_probability,decision,reason,outcome,created_at)
            VALUES(?,?,?,'repair','lean','TOOL_VERIFIED',?,?,?,'fixture',?,'2021-05-04')""",
            (str(i),str(i),mid,p,p,decision,outcome))
        conn.commit()
    for n in [0,7,8,15,16,23,24,49,50]:
        seed(n,ignore=8)
        expected = store.metacognition_enforcement_gate()
        assert expected['ready']==(n>=50)
        assert read(db,'monitor-gate') == [expected]
        for task,category in [('repair','TOOL_VERIFIED'),('repair','USER_STATED'),('other','UNKNOWN')]:
            for raw in (0.0,0.91,1.0):
                kwargs = dict(raw_probability=raw,task_type=task,source_category=category)
                target = store.calibrate_metacognitive_probability(**kwargs)
                actual = read(db,'calibrate',json.dumps(kwargs))
                assert actual==[target],(actual,target)
    for options in [dict(p=0.2),dict(p=0.75),dict(used=19),dict(bad=6),dict(used=0),dict(p=1.0,bad=5)]:
        seed(50,**options)
        expected = store.metacognition_enforcement_gate()
        assert read(db,'monitor-gate')==[expected]
        assert expected['ready']==(options.get('bad')==5)
    assert not conn.execute('SELECT count(*) FROM metacognitive_predictions WHERE applied=1').fetchone()[0]
    print('prior/task-source/task/global calibration, labels, Brier, ECE, use risk and pending exclusion passed')


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    db = Path(tmp)/'monitor.db'
    store = Store(db)
    db.chmod(0o600)
    try:
        exercise(store,db)
    finally:
        store.close()
