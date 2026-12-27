"""Procedure diagnostics, not a workflow recommendation."""
from datetime import datetime,timedelta,timezone
from reader import Path, tempfile, isolate, read, json

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'procedures.db'
    s=isolate(tmp)(db)
    db.chmod(0o600)
    from _cortex_bench_src import procedure_confidence as pc,procedure_validation as pv
    now=datetime(2026,2,1,tzinfo=timezone.utc)
    c=s._conn
    count=0
    def check(pid):
        global count
        a=pc.confidence(s,pid,now=now)
        b=pv.validate(s,pid)
        before=c.serialize()
        got,=read(db,'procedure-report',json.dumps([pid,now.isoformat()]))
        assert c.serialize()==before
        want=dict(confidence=a.verdict,validation=b.verdict)
        if a.verdict!='unreadable':
            want.update(successes=a.successes,failures=a.failures,idle_days=a.idle_days,score=a.confidence,parts=a.parts(),required=b.required,streak=b.streak)
        assert got==want,(pid,got,want)
        count+=1
    def gate(ids):
        expected=pv.gate(s,ids).as_dict()['verdicts']
        before=c.serialize()
        actual=read(db,'procedure-gate',json.dumps(ids))
        assert c.serialize()==before
        fields={'procedure_id','required','successes','failures','streak','verdict'}
        assert actual==[{k:v for k,v in row.items() if k in fields} for row in expected]
    gate(['missing',' missing ',''])
    check('missing')
    pc._ensure(s)
    for age in (-1,0,45,180,181):
        for sequence in ('','s','f','ss','sss','ssss','sssf','fs','ffss','fsss','ssff','fffs'):
            uid=f'sample-{age}-{sequence}'
            with c:
                for i,grade in enumerate(reversed(sequence)):
                    moment=now-timedelta(days=age+i)
                    c.execute('insert into procedure_outcomes values(?,?,?,?)',(uid,pc.SUCCESS if grade=='s' else pc.FAILURE,moment.isoformat(),'never expose this note'))
            check(uid)
    gate(['sample-0-fsss','sample-0-sssf','sample-0-fsss','sample-0-ss','missing'])
    with c:
        c.execute('alter table procedure_outcomes rename column outcome to damaged')
    check('broken')
    gate(['broken'])
    s.close()
    print(count,'paired confidence and validation diagnostics, absent and malformed tables passed')
