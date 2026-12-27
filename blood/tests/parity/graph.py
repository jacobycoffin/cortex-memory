"""Single-root activation on typed edges, including excluded memberships."""
from reader import add, read, isolate, Path, tempfile, math


def exercise(store, db):
    ids = [add(store, f'The {item} is in room {i}.') for i,item in enumerate(
        ['desk','lamp','book','fork','lantern','pencil','hammer','chair'])]
    def link(a,b,relation):
        assert store.add_edge(ids[a],ids[b],relation,evidence_type='manual',explanation='Fixture relationship')
    link(0,1,'related')
    link(2,1,'supports')
    link(3,0,'supersedes')
    link(0,4,'contradicts')
    link(5,0,'co_used')
    link(1,5,'same_context')
    link(6,5,'sleep_replay')
    def compare():
        for seed in ids:
            for depth,op in enumerate(['association','association2'],1):
                ref = store.association_scores({seed:1.0},depth=depth)
                actual = {r['id']:r['score'] for r in read(db,op,seed)}
                assert actual.keys() == ref.keys(), (depth,ids.index(seed),len(ref),len(actual))
                assert all(math.isclose(actual[k],v,abs_tol=1e-12) for k,v in ref.items())
    compare()
    def activated(index):
        return {ids.index(x['id']) for x in read(db,'association2',ids[index])}
    assert activated(0) == {0,1,2,3,5,6}, activated(0)
    assert activated(2) == {2} and activated(3) == {3}
    store._conn.execute("UPDATE memory_recall_memberships SET revoked_at='2020-01-01' WHERE memory_id=?",(ids[1],))
    store._conn.commit()
    compare()
    assert activated(0) == {0,3,5,6}
    print('typed directed and symmetric association, isolated root and revoked bridge passed')


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    db = Path(tmp)/'graph.db'
    store = Store(db)
    db.chmod(0o600)
    try:
        exercise(store,db)
    finally:
        store.close()
