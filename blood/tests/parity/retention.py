"""Synthetic, dry only. Python maintenance itself appends a log, native must not."""
from reader import Path, tempfile, isolate, add, read, _cortex_modules
import importlib
import math


def exercise(store,db):
    c = store._conn
    assert read(db,'retention')==[]
    ids = [add(store,f'The {word} is in cabinet number {i}.') for i,word in enumerate(
        ['thermometer','scarf','spool','photo','quilt','radio','ribbon','bucket','drill','dowel','jar','glove'])]
    c.execute("UPDATE memories SET updated_at='2001-01-01T00:00:00+00:00',importance=0.15,confidence=0.3")
    c.execute("UPDATE memories SET state='cold' WHERE id=?",(ids[1],))
    c.execute("UPDATE memories SET protected=1 WHERE id=?",(ids[2],))
    c.execute("UPDATE memories SET pinned=1 WHERE id=?",(ids[3],))
    for uid,kind in zip(ids[4:7],['identity','preference','prospective']):
        c.execute('UPDATE memories SET kind=? WHERE id=?',(kind,uid))
    c.execute('UPDATE memories SET importance=0.90 WHERE id=?',(ids[7],))
    c.execute('UPDATE memories SET last_helpful_at=created_at WHERE id=?',(ids[8],))
    c.execute("UPDATE memories SET source_type='tool_execution' WHERE id=?",(ids[9],))
    c.commit()
    hold = importlib.import_module('_cortex_bench_src.legal_hold')
    assert hold.place(store,[ids[10]],reason='fixture').placed==[ids[10]]
    def compare():
        expected = store.maintenance(dry_run=True)
        mark = c.execute('pragma data_version').fetchone()[0]
        rows = read(db,'retention')
        assert mark==c.execute('pragma data_version').fetchone()[0]
        assert not set(ids[2:8]+[ids[10]]) & {x['id'] for x in rows}
        for action in ['cold','archived']:
            assert set(expected['memory_ids'][action])=={x['id'] for x in rows if x['action']==action}
        for row in rows:
            if row['action']!='keep':
                assert row['score']==expected['retention_scores'][row['id']]
                assert row['reason']==expected['reasons'][row['id']]
        assert {x['action'] for x in rows}=={'keep','cold','archived'}
        return {x['id']:x['score'] for x in rows}
    baseline = compare()
    uid = ids[11]
    assert not read(db,'experience',uid)
    def event(i,kind,outcome=''):
        c.execute("""INSERT INTO memory_experience_events
          (event_id,event_type,memory_id,task_id,session_id,outcome,evidence_key,event_day,created_at)
          VALUES (?,?,?,?,?,?,?,?,?)""",(str(i),kind,uid,str(i),str(i),outcome,str(i),f'2021-01-{i:02}', '2021-01-01'))
    c.execute('UPDATE memories SET retrieved_count=700,injected_count=50 WHERE id=?',(uid,))
    c.commit()
    assert compare()==baseline
    for i in range(1,5): event(i,'memory_selected')
    c.commit()
    assert compare()[uid]<baseline[uid]
    for i in range(5,9): event(i,'memory_used')
    event(9,'outcome_labeled','validated')
    event(10,'outcome_labeled','harmful')
    c.commit()
    assert read(db,'experience',uid)==[store.memory_experience_strengths([uid])[uid]]
    assert compare()[uid]>baseline[uid]
    retriever = _cortex_modules()[1](store,semantic_weight=0.0)
    target = retriever.search('glove',limit=10,token_budget=1000000,graph_depth=0)
    native = read(db,'rank','glove')
    assert target[0].memory['id']==native[0]['id']==uid
    assert math.isclose(target[0].score,native[0]['score'],abs_tol=1e-6),(target[0].score,native[0]['score'])
    print('dry retention, protected kinds, legal hold, outcome spacing, selection inhibition, ranking passed')


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    db = Path(tmp)/'retention.db'
    store = Store(db)
    db.chmod(0o600)
    try:
        exercise(store,db)
    finally:
        store.close()
