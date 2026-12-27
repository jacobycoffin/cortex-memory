"""Offline counter unit vectors, NOT requests, judge responses or measurements."""
from lifecycle import fixture,module,json,subprocess,add
from reader import read,Path
import os,sqlite3,sys

with fixture() as (s,db,c):
    quotes,events=module('quotes'),module('jev_live')
    before=c.serialize()
    labels=[{},dict(event='guard',latency_ms=True),dict(event='other',latency_ms=0),
            dict(event='links',links=[None,None],latency_ms=42),dict(event='links',links={},latency_ms=2.5),
            dict(event='admission'),dict(event='admission',path='builtin_memory_review',action='defer',latency_ms=15),
            dict(event='admission',action='defer',latency_ms=8)]
    for n in range(len(labels)+1):
        actual,=read(db,'event-counts',json.dumps(labels[:n]))
        expected=events.summarize(labels[:n])
        assert actual==expected,(n,actual,expected)
    for bad in [[None],{},[dict(event='admission',path='forbidden')],[dict(event='admission',action='forbidden')]]:
        read(db,'event-counts',json.dumps(bad),reject=True)
    assert c.serialize()==before
    def check():
        before=c.serialize()
        actual,=read(db,'quote-counts')
        assert before==c.serialize()
        expected=quotes.report(s)
        del expected['by_kind']
        assert actual==expected
    check()
    for i,(content,notes) in enumerate([
        ('The map needs a lighthouse.',[]),('The Harbor uses PORT 8100.',['Port 8200','PORT 8200 and harbor']),
        ('The marker is blue.',['The shipment arrives tomorrow.']),('red green blue',['blue sand stone']),
        ('the and for',['should not']),('The link node-id_2 remains',['node-id_2']),
    ]):
        mid=add(s,content)
        for note in notes:
            assert quotes.record(s,mid,note)
            assert not quotes.record(s,mid,note)
        result=quotes.verify(s,mid)
        before=c.serialize()
        assert read(db,'quote-overlap',json.dumps([content,*notes]))==[dict(quoted=result.quoted,overlap=result.overlap,drifted=result.drifted)]
        assert c.serialize()==before
        check()
    assert quotes.record(s,'other','Another note',kind='proposal')
    check()
    other=db.parent/'other.db'
    target=sqlite3.connect(other)
    c.backup(target)
    target.close()
    output=subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/quotes.py','--db',other],text=True,timeout=15)
    totals,=read(db,'quote-counts')
    assert output.splitlines()[1]=='coverage: {memories_with_quotes}/{memories} memories ({coverage:.1%})'.format(**totals)
    print('Nine counter vectors, six quote overlaps, mixed coverage and script summary; no decision-log access')
