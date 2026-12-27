"""Synthetic system/version requirements on the private operator rank path."""
import json
import math
from pathlib import Path
import tempfile
from reader import read, isolate, _cortex_modules

with tempfile.TemporaryDirectory() as tmp:
    db = Path(tmp)/'context.db'
    store = isolate(tmp)(db)
    db.chmod(0o600)
    from _cortex_bench_src.retrieval import RetrievalContext
    text = 'The saffron turbine uses a cobalt rotor.'
    q = 'saffron turbine'
    uid, fresh = store.add_memory(text, source_type='benchmark', source_category='TOOL_VERIFIED',
        approval_state='operator_approved', storage_policy='explicit', context_mode='context_dependent',
        applicable_systems=['Orchid', 'Atlas'], applicable_versions=['v1'],
        valid_from='2020-01-01T00:00:00+00:00', valid_to='2090-01-01T00:00:00+00:00')
    assert fresh and store.fts_search(q)
    engine = _cortex_modules()[1](store, semantic_weight=0, semantic_model_id=None)
    engine.density_budget_enabled = False
    count = 0
    for systems in ([], ['orchid'], ['orchid','other'], ['ORCHID','atlas']):
        for versions in ([], ['v10'], ['V1']):
            for date in ('', '2020-01-01', '2090-01-01'):
                ctx = RetrievalContext(applicable_systems=tuple(systems), applicable_versions=tuple(versions))
                hits = engine.search(q, context=ctx, graph_depth=0, limit=10, token_budget=1000000,
                    temporal_mode='historical' if date else 'current', as_of=date or None)
                expected = [uid] if systems==['ORCHID','atlas'] and versions==['V1'] else []
                assert [x.memory['id'] for x in hits]==expected, (systems,versions,date,hits)
                arg = json.dumps(dict(query=q,systems=systems,versions=versions,as_of=date))
                native = read(db,'rank-context',arg)
                assert [x['id'] for x in native]==expected, (arg,native)
                if hits:
                    assert math.isclose(native[0]['score'],hits[0].score,abs_tol=1e-6), (native,hits)
                count += 1
    # An inclusive date boundary must not round the next microsecond down.
    for offset in ('+00:00', '-04:00'):
        hour = '2020-01-01T00' if offset == '+00:00' else '2019-12-31T20'
        for fraction in ('000000','000001','000499','000500','999999'):
            start = f'{hour}:00:00.{fraction}{offset}'
            with store._conn:
                store._conn.execute('UPDATE memories SET valid_from=? WHERE id=?',(start,uid))
            hits = engine.search(q, context=ctx, graph_depth=0, limit=10, token_budget=1000000,
                                 temporal_mode='historical', as_of='2020-01-01')
            native = read(db,'rank-context',arg.replace('2090-01-01','2020-01-01'))
            # Python discounts a future fact rather than excluding it.
            assert [x.memory['id'] for x in hits] == [uid]
            assert [x['id'] for x in native] == ([uid] if fraction=='000000' else []), start
    assert not read(db,'rank',q)
    for date in ('2019-12-31','2090-01-02'):
        assert not read(db,'rank-context',json.dumps(dict(query=q,systems=systems,versions=versions,as_of=date)))
    read(db,'rank-context',arg.replace('2090-01-01','bad'),reject=True)
    with store._conn:
        store._conn.execute("UPDATE memories SET scope_json=? WHERE id=?", (json.dumps({'channel':'amber'}),uid))
    assert not read(db,'rank-context',arg)
    store.close()
    print(count,'ordered context comparisons, date boundaries, fail-closed scope and date controls')
