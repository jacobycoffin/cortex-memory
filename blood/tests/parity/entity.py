"""Alias expansion, supersession pairs and entity timelines on v34."""
import dataclasses
import importlib
import json
from reader import Path, add, isolate, read, tempfile


def exercise(store,db):
    aliases = importlib.import_module('_cortex_bench_src.aliases')
    timeline = importlib.import_module('_cortex_bench_src.entity_timeline')
    conn = store._conn
    assert not read(db,'timeline','Harbor')
    assert not read(db,'aliases','Harbor')
    assert not conn.execute("SELECT 1 FROM sqlite_master WHERE name='entity_aliases'").fetchone()
    ids = []
    for i,(name,year) in enumerate([('Harbor',2010),('Blue Bay',2018),('Harbor',2005),('Harbor',2018),('Elsewhere',2017)]):
        uid = add(store,f'Buoy number {i} was painted on the pier.')
        ids.append(uid)
        conn.execute('UPDATE memories SET entities_json=?,observed_at=?,supersedes_id=? WHERE id=?',
                     (json.dumps([name]),f'{year}-01-02T00:00:00+00:00',ids[0] if i==1 else None,uid))
    conn.commit()
    for name in ['Blue Bay','Marina','Blue Bay']:
        aliases.add(store,'Harbor',name)
    aliases.add(store,'Coast','Blue Bay')
    def serialize(value):
        return json.loads(json.dumps(value,default=lambda x:x.isoformat()))
    for name in ['Harbor','Blue Bay','The blue_bay!', 'Marina','Unknown']:
        expected = aliases.resolve(store,name)
        assert read(db,'resolve',name)==([expected] if expected else [])
        assert read(db,'aliases',name)==[dataclasses.asdict(x) for x in aliases.aliases_for(store,name)]
        events = [dataclasses.asdict(x) for x in timeline.timeline(store,name)]
        assert read(db,'timeline',name)==serialize(events),name
        assert read(db,'changes',name)==serialize(timeline.changes(store,name))
        assert read(db,'entity-summary',name)==[timeline.summarise(store,name)]
    assert len(read(db,'changes','Harbor'))==1
    assert [e['memory_id'] for e in read(db,'timeline','Harbor')]==[ids[2],ids[0],ids[1],ids[3]]
    print('absent optional aliases, ambiguous names, folded aliases, timeline ties and supersession pairs passed')


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    db = Path(tmp)/'entity.db'
    store = Store(db)
    db.chmod(0o600)
    try:
        exercise(store,db)
    finally:
        store.close()
