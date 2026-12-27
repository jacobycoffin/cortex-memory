"""Operator-only security, evidence and replay projections."""
from dataclasses import asdict
from lifecycle import fixture, module, add, call, json
from reader import read

with fixture() as (s, db, c):
    a = add(s, 'An amber globe sits behind the astronomical clock.')
    b = add(s, 'A telescope is stored on the observatory shelf.')
    hold = module('legal_hold')
    call(db, 'hold', 'unknown', reject=True)
    assert call(db, 'hold', a) == [{'held':1,'pinned':1}]
    assert hold.is_held(s,a)
    call(db, 'suppress', a, reject=True)
    assert call(db, 'release', a) == [{'held':0,'pinned':1}]
    assert not hold.is_held(s,a) and s.get_memory(a)['pinned']
    call(db, 'release', a, reject=True)
    for origin in [None, 'legacy_unattributed','explicit_wikilink','user_feedback']:
        if origin:
            s.add_edge(a,b,'related', weight=0.2, evidence_type=origin, evidence_key=origin, explanation='fixture')
        for args in [[a,b],[b,a,'related'],[a,b,'other']]:
            assert read(db,'provenance',json.dumps(args)) == [module('edge_provenance').provenance(s,*args).as_dict()]
    assert read(db,'storage-cost') == [asdict(x) for x in module('storage_cost').by_kind(s)]
    assert read(db,'timings') == []
    for i in range(17):
        stages = {'cache_lookup':0} if i%5==0 else {'fts':i,'graph':2,'reranked_count':128,'render':1}
        c.execute("insert into recall_runs(recall_id,mode,requested_limit,token_budget,prepare_ms,stage_ms_json,created_at) values(?,'default',1,300,?,?,'2025-01-01')",(str(i),i+4,json.dumps(stages)))
    c.commit()
    expected = module('recall_timing').stage_percentiles(s).as_dict()
    total, *stages = read(db,'timings')
    assert total['runs'] == expected['runs'] and stages == expected['stages']
    assert all(total[k]==v for k,v in expected['prepare_ms'].items())
    reconcile=module('latency_reconcile')
    def profile(window):
        before=c.serialize()
        expected=reconcile.stage_profile(s,window=window).as_dict()
        assert read(db,'latency-profile',str(window))==[expected],window
        assert before==c.serialize()
    for window in [0,1,2,3,4,11,17,500]:profile(window)
    with c:
        for i,stages in enumerate(['{','[]','null',json.dumps({'semantic':4,'foo_count':5,'embed':4,'render':'late'}),json.dumps({'semantic':6,'embed':6})]):
            c.execute("insert into recall_runs(recall_id,mode,requested_limit,token_budget,prepare_ms,stage_ms_json,created_at) values(?,'default',1,300,?,?,'2025-01-02')",(f'z{i}',i+6,stages))
    for window in [1,2,3,4,5,10,21,22,500]:profile(window)
    assert read(db,'latency-profile')==[reconcile.stage_profile(s).as_dict()]
    with c:
        c.execute("update recall_runs set stage_ms_json=? where recall_id='z4'",(json.dumps({'sk'+'-'+'x'*36:1}),))
    read(db,'latency-profile',reject=True)
    replay = module('recall_replay')
    text = 'Observatory notes:\n  a blue globe — 月\n'
    assert replay.record(s,'synthetic',text,memory_ids=[a])
    c.commit()
    mark = c.execute('pragma data_version').fetchone()[0]
    assert read(db,'replay','synthetic') == text and replay.verify(s,'synthetic',text)
    assert mark == c.execute('pragma data_version').fetchone()[0]
    c.execute("update recall_replay set block_text='tampered'")
    c.commit()
    assert not replay.verify(s,'synthetic','tampered')
    read(db,'replay','synthetic',reject=True)
    read(db,'replay','unknown',reject=True)
    print('hold/release, evidence provenance, storage cost, timings and verified Unicode replay passed')
