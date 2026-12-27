"""The offline session splitter and balanced task allocator are different."""
from lifecycle import fixture,module,json
from reader import read
from collections import Counter,defaultdict

with fixture() as (s,db,c):
    ab,rs=module('ab_policy'),module('research')
    before=c.serialize()
    policies=set()
    for i in range(50):
        session=f'case-{i}'
        policy=ab.assign(session)
        policies.add(policy)
        assert read(db,'session-policy',json.dumps([session]))==[policy]
    assert policies==set(ab.POLICIES)
    for block in ('','BLUE     light','storage\ncache','Blue lantern','The yellow sign.'):
        for relevant in [[],['blue light'],['  ','storage cache','yellow sign'],['storage only','lantern']]:
            assert read(db,'coverage-check',json.dumps([block,*relevant]))==[ab.coverage_judge(relevant)(block)]
    assert before==c.serialize()
    counts=defaultdict(Counter)
    def probe(i,active):
        fields=[f'session-{i%4}',f'   CACHE \t  Anchor  {i%7}  ',('analysis','code')[i%2]]
        before=c.serialize()
        got=read(db,'assignment-preview',json.dumps(fields))
        assert before==c.serialize()
        expected=rs.assign_recall_condition(s,session_id=fields[0],query=fields[1],task_type=fields[2])
        if not active:
            assert got==[None] and expected is None
            return
        assert got==[dict(condition=expected['condition'],random_bucket=expected['random_bucket'])],(got,expected)
        counts[fields[2]][expected['condition']]+=1
    probe(0,False)
    rs.set_recall_experiment(s,active=True)
    for i in range(60):probe(i,True)
    assert all(x==Counter({name:10 for name in rs.RECALL_CONDITIONS}) for x in counts.values())
    rs.set_recall_experiment(s,active=False)
    probe(61,False)
    for bad in ([],['x','q'],['x','é','code'],['x','x\0y','code']):
        read(db,'assignment-preview',json.dumps(bad),reject=True)
    print('50 session buckets, 20 coverage checks and 60 balanced assignments on two tasks; no native writes')
