"""Compare the same safe pool, including direct graph votes and revocation."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, _cortex_modules
from scale import corpus

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'graph.db'
    store = isolate(home)(db)
    db.chmod(0o600)
    docs, _ = corpus(64, 4)
    ids = [store.add_memory(text, source_type='mcp', source_category='AGENT_INFERENCE',
            approval_state='operator_approved', storage_policy='explicit')[0] for text in docs]
    oracle = _cortex_modules()[1](store, semantic_weight=0.0, semantic_pool=1,
                                semantic_model_id=None, semantic_floor=0.0)
    def check(query):
        want = oracle.search(query, limit=6, token_budget=900, graph_depth=1)
        got = json.loads(subprocess.check_output([ROOT/'cortex-bin','--db',db,'search',query],
                          env={'PATH':'','HOME':home},timeout=10))
        assert [h['id'] for h in got] == [h.memory['id'] for h in want], (query,got,want)
        for row, ref in zip(got,want,strict=True):
            assert abs(row['score']-ref.score)<0.00006, (row,ref.score)
            row=row.copy()
            expected=ref.as_dict()
            # Independent wall clocks may straddle a five-place rounding edge.
            for key in ('score',): assert abs(row.pop(key)-expected.pop(key))<0.000011
            components=row.pop('components');target=expected.pop('components')
            assert row==expected and components.keys()==target.keys()
            assert all(abs(v-target[k])<0.000011 for k,v in components.items())
        return got
    for query in ('jade compass','crimson umbrella','cobalt compass','azure umbrella'):
        check(query)
    before = check('azure compass')
    assert store.add_edge(ids[62],ids[6],'related',evidence_type='manual',explanation='Fictional pair')
    after = check('azure compass')
    assert before != after
    store._conn.execute("UPDATE memory_recall_memberships SET revoked_at='2025-01-01' WHERE memory_id=?", (ids[6],))
    store._conn.commit()
    assert ids[6] not in [h['id'] for h in check('azure compass')]
    store.close()
    print('Direct seed normalization, linked candidates and revocation matched Python')
