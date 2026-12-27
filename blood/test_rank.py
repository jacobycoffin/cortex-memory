import tempfile,os
from pathlib import Path
from engine import execute
with tempfile.TemporaryDirectory() as d:
    log=Path(d)/'events'
    def op(action,uid,value='-'):return execute(log,action,'test',uid,value)
    def hits(q):return [x.split('\t')[1] for x in op('search','-',q) if x!='MISS']
    def reject(*args):
        before=log.read_bytes()
        try:op(*args)
        except ValueError:assert log.read_bytes()==before;return
        raise AssertionError(args)
    for uid,text in [('a','tomato watering'),('b','tomato planting'),('c','hose fitting'),('d','tool shed')]:op('remember',uid,text)
    execute(log,'remember','test2','x','tomato')
    assert hits('tomato')==['b','a'];op('feedback','a','useful');assert hits('tomato')==['a','b']
    for _ in range(8):op('feedback','a','useful')
    assert op('search','-','tomato tomato')[0].split('\t')[5]=='6'
    assert hits('tomato planting')[0]=='b' and not hits('unseen')
    op('feedback','a','reset');assert hits('tomato')==['b','a']
    op('feedback','b','wrong');assert hits('tomato')==['a','b']
    reject('link','a','x');reject('link','a','a');reject('feedback','a','bad')
    op('link','a','c');op('link','a','c');op('link','c','d')
    assert hits('watering')==['a','c'] and hits('hose')==['c','d','a']
    op('archive','c');assert hits('watering')==['a'];reject('neighbors','c')
    op('restore','c');assert hits('watering')==['a','c']
    op('unlink','a','c');assert hits('watering')==['a'] and hits('hose')==['c','d']
    op('link','a','c');op('correct','c','updated hose');assert hits('watering')==['a'] and hits('hose')==['c']
    op('correct','b','tomato seed');assert hits('tomato')==['b','a']
    for i in range(14):op('remember',str(i),f'peat {i}')
    assert hits('peat')==list(map(str,range(13,3,-1)))
    print('Graph, feedback, correction reset, scope, top-10: PASS')
