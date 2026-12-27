from engine import execute
from pathlib import Path
import tempfile
with tempfile.TemporaryDirectory() as d:
    log=Path(d)/'sandbox'
    def op(action,uid,value='-',scope='demo'):return execute(log,action,scope,uid,value)
    def hits(q):return [x.split('\t')[1] for x in op('search','-',q) if x!='MISS']
    op('remember','a','Orchid greenhouse watering')
    op('remember','b','Orchid greenhouse thermostat')
    op('remember','c','Orchid farm inventory')
    op('remember','foreign','Orchid greenhouse private','demo2')
    assert hits('watering')==['a','b']
    assert op('discover','a')==['AUTO\tb\tOrchid greenhouse thermostat']
    op('unlink','a','b');assert hits('watering')==['a'] and hits('thermostat')==['b']
    op('link','a','b');assert hits('watering')==['a','b']
    op('correct','b','Farm thermostat');assert hits('watering')==['a']
    op('remember','copy','Orchid greenhouse watering');assert hits('watering')==['copy']
    assert len(op('copies','copy'))==2
    op('archive','copy');assert hits('watering')==['a'];op('restore','copy')
    op('correct','copy','Orchid greenhouse watering postponed');assert len(op('copies','copy'))==1
    assert set(hits('watering'))=={'a','copy'}
    op('remember','old','chartreuse notebook');op('feedback','old','useful')
    op('remember','new','chartreuse pencils');assert hits('chartreuse')[0]=='old'
    for i in range(10):op('remember',str(i),'other','foreign')
    assert hits('chartreuse')[0]=='old'
    for i in range(7):op('remember',str(i),'other')
    assert hits('chartreuse')==['new','old']
    assert op('search','-','chartreuse')[1].split('\t')[5]=='3'
    assert 'notebook' in op('history','old')[0]
    print('Inferred links, unlink veto, duplicates, isolation and feedback decay PASS')
