"""Different token sets for core polarity vs. lifecycle interference."""
from lifecycle import fixture,module,json,add
from reader import read
import math

with fixture() as (s,db,c):
    contradiction,pruning=module('contradiction'),module('interference_pruning')
    def check(left,right,one='',two='',same=False):
        first=dict(id='a',content=left,subject='  Chart ',predicate='IS',object_value=one)
        second=dict(id='a' if same else 'b',content=right,subject='chart',predicate='is',object_value=two)
        why=contradiction.conflicts_with(first,second)
        expected='none' if why is None else 'value' if why.startswith('same claim') else 'polarity'
        overlap=pruning.similarity(left,right)
        got,=read(db,'claim-pair',json.dumps([first,second]))
        assert got['conflict']==expected and math.isclose(got['similarity'],overlap,abs_tol=1e-12),(left,right,why,got)
        assert got['near']==(pruning.NEAR_DUPLICATE<=overlap<1.0)
        return got
    before=c.serialize()
    for neg in contradiction._NEGATIONS:
        for suffix in ('',' at all',' with extra paint',' ever',' now'):
            left='The marker is blue'
            right=f'The marker is {neg} blue{suffix}'
            check(left,right)
            check(right,left)
    check('with no preamble','without a preamble')
    check('x_y j-k','x_y j-k','BLUE',' blue ')
    assert check('blue','not blue','red','blue')['conflict']=='value'
    assert check('blue','not blue','red','blue',True)['conflict']=='none'
    assert c.serialize()==before
    text=' '.join(f'word{i}' for i in range(20))
    alternative=' '.join(text.split()[:17])
    assert check(text,alternative)['near']
    assert not check(text,' '.join(text.split()[:16]))['near']
    assert not check(text,text)['near']
    add(s,text)
    add(s,alternative)
    before=c.serialize()
    plan=pruning.plan(s,include_contradictions=False)
    assert len(plan.items)==1 and plan.items[0].action==pruning.DECIDE
    assert before==c.serialize()
    read(db,'claim-pair','[]',reject=True)
    print('Paired polarity, typed conflict, self exclusion and 0.85 interference threshold; no merge')
