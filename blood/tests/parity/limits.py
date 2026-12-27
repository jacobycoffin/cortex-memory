"""P-ADM: default budget, quota and independent evidence boundaries."""
from dataclasses import asdict
from datetime import datetime, timezone, timedelta
from reader import Path, isolate, read, json, tempfile, add

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'fiction.db'
    s=isolate(tmp)(db)
    db.chmod(0o600)
    from _cortex_bench_src import promotion_gate as gate, quota, write_throttle as budget
    c=s._conn
    text='The meadow lighthouse uses amber lamps.'
    for i,sid in enumerate(['a','a','a','b','c']):
        body=text if sid!='b' else 'The orchard is green.'
        c.execute('insert into episodes(session_id,user_content,assistant_content,created_at,content_hash) values(?,?,?,?,?)',
                  (sid,body,'',f'2025-02-0{1+i//3}',str(i)))
        c.commit()
        expected=gate.ready(s,text).as_dict()
        actual=read(db,'promotion',text)
        assert actual=={k:expected[k] for k in actual},actual
        assert actual['ready']==(i==4)
    moment=datetime(2025,1,1,12,tzinfo=timezone.utc)
    for session,turn,amount,dt in [('a','',0,0),('a','',4,0),('a','',1,0),('a','new',20,0),
                                   ('a','next',0,0),('a','last',15,1),('a','final',0,2),('b','final',0,2)]:
        at=moment+timedelta(hours=dt)
        if amount: budget.record(s,session,turn_id=turn,at=at,count=amount)
        expected=asdict(budget.check(s,session,turn_id=turn,at=at))
        args=json.dumps([session,turn,at.strftime('%Y%m%dT%H')])
        assert read(db,'write-budget',args)==expected,expected
    add(s,text)
    assert read(db,'quota')==[asdict(quota.status(s))]
    s.close()
    print('independent promotion support, throttle precedence and quota passed')
