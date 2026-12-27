"""Preload confidence selection versus ordinary inline diversity."""
from lifecycle import fixture,module
from reader import read

with fixture() as (s,db,c):
    engine=module('retrieval').MemoryRetriever(s,semantic_weight=0.0,semantic_model_id=None)
    assert engine.density_budget_enabled
    for i in range(9):
        body=f'The violet lantern uses a brass marker at platform {i}.'
        s.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',
            storage_policy='explicit',importance=.8-.03*i,subject='lantern',predicate='location',object_value='platform')
    s.add_memory('The violet sign is made of quartz.',source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit',importance=.01)
    assert not c.execute('SELECT 1 FROM edges').fetchone()
    counts={}
    for query in ('violet lantern','the brass marker','platform','absentnonword'):
        for budget in (700,1999,2000,4000):
            for cap in (1,6,10):
                expected=engine.search(query,limit=cap,token_budget=budget,graph_depth=1)
                target=[x.memory['id'] for x in expected]
                before=c.serialize()
                ids=[x['id'] for x in read(db,'rank-seeds',query,cap,budget)]
                assert c.serialize()==before
                assert ids==target,(query,budget,cap,len(ids),len(target),ids==target)
                counts[query,budget,cap]=len(ids)
    assert counts['violet lantern',2000,10]>counts['violet lantern',1999,10]
    print('48 ordered default comparisons around the preload threshold; no DB changes')
