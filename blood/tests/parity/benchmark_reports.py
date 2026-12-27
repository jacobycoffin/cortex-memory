"""Numerical unit vectors, not measurements or evidence of model performance."""
import os,runpy,random
from lifecycle import fixture,module,json
from reader import read,Path

with fixture() as (s,db,c):
    scripts=Path(os.environ['CORTEX_SRC'])/'scripts'
    percentile=runpy.run_path(str(scripts/'benchmark_recall.py'))['percentiles']
    reduction=runpy.run_path(str(scripts/'benchmark_cache.py'))['_reduction']
    summary=module('benchmarking').summarize_dashboard_benchmark
    before=c.serialize()
    rng=random.Random(311)
    for n in (1,2,3,4,5,19,20,21,39,40,41,99,100,101,200):
        values=[rng.randint(0,1000)/100 for _ in range(n)]
        assert read(db,'latency-percentiles',json.dumps(values))==[percentile(values)]
    for base,candidate in [(0,1),(1,0),(2,2),(3,2),(11,18),(7,2)]:
        assert read(db,'cache-reduction',json.dumps([base,candidate]))==[dict(percent=reduction(base,candidate))]
    for recall,mrr in [(0,0),(-1,2),(1,1),(.98,.95),(.98,.94),(.97,.94)]:
        for p95,tokens in [(0,0),(50,250),(50.001,250.1),(125,513)]:
            target=dict(corpus_memories=50,queries=13,cortex=dict(recall_at_k=recall,mrr=mrr,precision_at_k=.14,
                    query_latency=dict(p50_ms=p95/2,p95_ms=p95),context_approx_tokens=dict(p50=tokens)),
                    default_built_in=dict(answer_coverage_rate=.27))
            report=dict(results=[dict(corpus_memories=25),target,dict(corpus_memories=50)])
            expected=summary(report)
            expected['states']=[v['state'] for v in expected.pop('recommendations')]
            for key in ['definitions','claim_boundary','targets']:del expected[key]
            got,=read(db,'benchmark-summary',json.dumps(report))
            assert got==expected,(got,expected)
    for key,values in [('latency-percentiles',['[]','[true,1]','[1e999]','[-1]']),('cache-reduction',['[2]','[1,false]']),('benchmark-summary',['{}','{"results":[{"queries":"hidden"}]}'])]:
        for value in values:read(db,key,value,reject=True)
    assert c.serialize()==before
    print('15 percentile boundaries, six reductions, 24 fixed-scale summaries and eight invalid vectors')
