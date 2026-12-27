"""Differential operator projections over a synthetic store; no provider access."""
from reader import add, read, isolate, Path, tempfile
import importlib


def exercise(store,db):
    temporal = importlib.import_module('_cortex_bench_src.as_of')
    conn = store._conn
    def check():
        before = conn.execute('pragma data_version').fetchone()[0]
        assert read(db,"stats") == [store.stats()]
        for uid in [a,b,c,"' OR 1=1 --"]:
            assert read(db,'neighbors',uid) == store.neighbors([uid])
            assert read(db,'versions',uid) == store.versions(uid)
            event = store.latest_lifecycle_event(uid)
            assert read(db,'lifecycle',uid) == ([event] if event else [])
            assert read(db,'history',uid) == temporal.history(store,uid)
        times = ['1900-01-01', *[v['system_from'] for v in store.versions(a)],'2099-12-31']
        for t in times:
            assert read(db,'believed',t) == [x.as_dict() for x in temporal.believed(store,t)]
        for lo,hi in zip(times,times[1:]):
            delta = temporal.changes(store,lo,hi)
            for key in ('learned','retired'):
                assert read(db,key,lo+'/'+hi) == delta[key]
        assert before == conn.execute('pragma data_version').fetchone()[0]
    assert read(db,'believed','2099-12-31') == []
    assert read(db,'stats') == [store.stats()]
    db.chmod(0o640)
    read(db,'stats',reject=True)
    db.chmod(0o600)
    alias = db.with_suffix('.link')
    alias.hardlink_to(db)
    read(db,'stats',reject=True)
    alias.unlink()
    a = add(store,'A copper lantern hangs at the west entrance.')
    b = add(store,'The extra wick is kept in a glass jar.')
    c = add(store,'A bicycle carries the spare battery.')
    check()
    assert store.add_edge(a,b,'related',evidence_type='manual',explanation='Equipment kit')
    assert store.add_edge(c,a,'related',evidence_type='manual',explanation='Equipment transport')
    assert len(store.neighbors([a])) == 2
    assert store.correct_memory(a,'A violet lantern hangs at the east entrance.',reason='fixture correction')
    assert store.set_state(b,'archived',reason='fixture archive',retention_score=0.2)
    assert store.latest_lifecycle_event(b)
    assert len(store.versions(a)) >= 2
    # Avoid collapsing two writes made in one wall-clock second.
    first, last = store.versions(a)[0], store.versions(a)[-1]
    conn.execute("UPDATE memory_versions SET system_from=?,system_to=? WHERE version_id=?",
                 ('2001-01-01T00:00:00+00:00','2002-01-01T00:00:00+00:00',first['version_id']))
    conn.execute("UPDATE memory_versions SET system_from=? WHERE version_id=?",
                 ('2002-01-01T00:00:00+00:00',last['version_id']))
    conn.commit()
    assert 'copper' in read(db,'believed','2001-01-01')[0]['content']
    assert 'violet' in read(db,'believed','2002-01-01')[0]['content']
    check()
    assert store.set_state(b,'active',reason='fixture restore')
    check()
    read(db,'retired','bad',reject=True)
    print('neighbors, versions, lifecycle, history, as-of boundaries and change windows passed')


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    db = Path(tmp)/'views.db'
    store = Store(db)
    db.chmod(0o600)
    try:
        exercise(store,db)
    finally:
        store.close()
