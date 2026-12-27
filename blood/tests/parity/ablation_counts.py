"""Observe real synthetic preparations. No training, sleep apply or model calls."""
import contextlib,io,sys,os,runpy
from lifecycle import fixture,json
from reader import Path,read
from unittest.mock import patch

with fixture() as (store,db,c):
    scripts=Path(os.environ['CORTEX_SRC'])/'scripts'
    def load(script):return runpy.run_path(str(scripts/(script+'.py')))
    load('benchmark_recall')
    prep=load('benchmark_adaptive')
    observed=[]
    def by_class(rows):
        observed.append([[x['task_class'],x['context_tokens_approx'],x['abstained'],x['answer_available']] for x in rows])
        return prep['_by_class'](rows)
    main=prep['main']
    output=db.parent/'actual.json'
    with patch.dict(main.__globals__,{'_by_class':by_class}),patch.object(sys,'argv',['benchmark_adaptive','--size','16','--memory-queries','4','--output',str(output)]),contextlib.redirect_stdout(io.StringIO()):
        assert main()==0
    expected=json.loads(output.read_text())['conditions']
    assert len(expected)==len(observed)==3
    for name,rows in zip(('fixed_verbose','fixed_compact','adaptive_compact'),observed):
        got,=read(db,'preparation-counts',json.dumps(rows))
        reference={k:v for k,v in expected[name].items() if k not in ('prepare_latency_ms','context_tokens_median_approx')}
        assert got==reference,(got,reference)
    direct=load('ablate_adaptive')
    rows=[]
    with direct['CortexMemory'](db.parent/'sample.db') as memory:
        ids=direct['_seed'](memory)
        original=memory.recall
        def capture(query,**kwargs):
            case=direct['CASES'][len(rows)]
            assert query==case['query']
            result=original(query,**kwargs)
            target=ids.get(case['expect_key'])
            selected=[item['id'] for item in result.memories]
            result.context()
            rows.append([case['needs_memory'],target in selected[:3],target in result.rendered_memory_ids,len(selected),result.context_tokens()])
            return result
        with patch.object(memory,'recall',capture):reference=direct['_measure'](memory,ids,1)
    got,=read(db,'adaptive-counts',json.dumps(rows))
    assert got=={k:v for k,v in reference.items() if not k.startswith('prepare_')},(got,reference)
    for op in ('adaptive-counts','preparation-counts'):
        for entry in ('[]','[[0]]','[null]'):read(db,op,entry,reject=True)
    print(sum(map(len,observed)),'provider turns,',len(rows),'baseline adaptive recalls, aggregate metrics only')
