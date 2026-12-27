"""Read a disposable Python-created WAL database. Never discover a profile."""
import json
import math
from pathlib import Path
import subprocess
import tempfile
from schema import ROOT, isolate
from python_arm import _cortex_modules


def read(db, op, arg='', *options, reject=False):
    p = subprocess.run([ROOT/'cortex-bin','--read-db',db,op,arg,*map(str,options)], capture_output=True,
                       env={'PATH':'', 'HOME':str(db.parent)}, text=True, timeout=8)
    if reject:
        assert p.returncode == 1 and not p.stdout, (op,p.returncode)
        return
    assert p.returncode == 0, (op,arg,p.returncode,p.stderr)
    return json.loads(p.stdout)


def add(store, text):
    uid, fresh = store.add_memory(text, source_type='benchmark', source_category='TOOL_VERIFIED',
                                  storage_policy='explicit')
    assert fresh
    return uid


def check(store, db):
    fixture = json.loads((ROOT/'fixture.json').read_text())
    ids = [add(store,text) for text in fixture['documents']]
    retriever = _cortex_modules()[1](store, semantic_weight=0.0, semantic_pool=1,
                                    semantic_model_id=None, semantic_floor=0.0)
    retriever.density_budget_enabled = False
    queries = [q['query'] for q in fixture['queries']]
    expected = [[h.memory['id'] for h in retriever.search(q, limit=10, token_budget=1000000,
                 graph_depth=0)] for q in queries]
    extra = ["'Mara'", "-umbrella-", 'the', '', 'Alder Alder', '" OR 1=1 --', "Tomas's houseboat", ' '.join(fixture['documents'][:5])]
    native = []
    conn = store._conn
    for q in queries + extra:
        target = store.fts_search(q)
        mark = conn.execute('PRAGMA data_version').fetchone()[0]
        rows = read(db, 'fts', q)
        assert mark == conn.execute('PRAGMA data_version').fetchone()[0]
        assert [h['id'] for h in target] == [h['id'] for h in rows], q
        assert all(math.isclose(a['fts_rank'],b['fts_rank'],rel_tol=1e-12) for a,b in zip(rows,target))
        native.append([h['id'] for h in rows[:10]])
    print('FTS ordered IDs and scores', len(native), 'matched')
    print('raw FTS vs MemoryRetriever',len(queries),'ordered differences',sum(a!=b for a,b in zip(native,expected)),
          'extra answers',sum(bool(a) and not b for a,b in zip(native,expected)),
          'missed answers',sum(not a and bool(b) for a,b in zip(native,expected)))
    ranked = [[h['id'] for h in read(db,'rank',q)] for q in queries]
    for q,a,b in zip(queries,ranked,expected):
        if a != b:
            print(q, list(map(ids.index,a)),list(map(ids.index,b)))
    print('rank ordered differences',sum(a!=b for a,b in zip(ranked,expected)),
          'extra answers',sum(bool(a) and not b for a,b in zip(ranked,expected)),
          'missed answers',sum(not a and bool(b) for a,b in zip(ranked,expected)))
    assert ranked == expected
    assert any(not row for row in ranked) and any(row for row in ranked)
    for q in queries:
        for limit,budget in [(1,100),(3,32),(5,10)]:
            hits = read(db,'rank',q,limit,budget)
            assert len(hits)<=limit and sum(x['cost'] for x in hits)<=budget
            target = retriever.search(q,limit=limit,token_budget=budget,graph_depth=0)
            assert [x['id'] for x in hits] == [x.memory['id'] for x in target], (q,limit,budget)
    assert not read(db,'rank','and the')
    read(db,'rank','violet',51,100,reject=True)
    print('rank count/token ceilings and Python selections matched')
    machine = add(store,'The violet server runs a SQLite database in /srv/lab.')
    add(store,'The previous solution fixed broken storage deployments.')
    probes = queries + extra + ['computer','backend','directory','database failure',
                               'storage deployments','repaired','/srv/lab.', 'lanterns']
    for q in probes:
        hits = store.feature_search(q)
        actual = read(db,'features',q)
        assert [x['id'] for x in actual] == [x['id'] for x in hits], (q,len(actual),len(hits))
        for a,b in zip(actual,hits):
            assert a['feature_matches'] == b['feature_matches'], q
            assert math.isclose(a['feature_score'],b['feature_score'],rel_tol=1e-12), q
    assert machine not in {x['id'] for x in read(db,'fts','computer')}
    assert machine in {x['id'] for x in read(db,'features','computer')}
    print('feature ranks, match counts and scores matched',len(probes))
    assert read(db,'fts','umbrella')
    with subprocess.Popen([ROOT/'cortex-bin','--rank-lines',db],stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,text=True,env={'HOME':str(db.parent),'PATH':''}) as p:
        try:
            def stream(q):
                p.stdin.write(q+'\n')
                p.stdin.flush()
                return {x['id'] for x in json.loads(p.stdout.readline())}
            assert ids[0] in stream('umbrella')
            assert not stream('and the')
            conn.execute("UPDATE memory_recall_memberships SET revoked_at='2020-01-01' WHERE memory_id=?",(ids[0],))
            conn.commit()
            assert ids[0] not in stream('umbrella')
            assert machine in stream('computer')
            conn.execute("UPDATE memories SET context_mode='context_dependent',scope_json=? WHERE id=?",
                         (json.dumps({'project':'garden'}),machine))
            conn.commit()
            assert machine not in stream('computer')
            conn.execute("UPDATE meta SET value='33' WHERE key='schema_version'")
            conn.commit()
            p.stdin.write('umbrella\n')
            p.stdin.flush()
            assert p.wait(timeout=5)==1 and not p.stdout.read()
        finally:
            if p.poll() is None:
                p.kill()
    print('fresh WAL visibility, scope refusal and schema invalidation passed')
    read(db,'rank','umbrella',reject=True)
    read(db,'fts','umbrella',reject=True)


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        Store = isolate(tmp)
        db = Path(tmp)/'synthetic.db'
        read(db,'fts','missing',reject=True)
        assert not db.exists()
        store = Store(db)
        db.chmod(0o600)
        try:
            alias = db.with_suffix('.alias')
            alias.symlink_to(db)
            read(alias,'fts','linked',reject=True)
            read(db,'invalid',reject=True)
            check(store, db)
        finally:
            store.close()
