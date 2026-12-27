"""An unbounded audit since the cutoff is not the same as the weekly window."""
from datetime import datetime,timedelta,timezone
from lifecycle import fixture,module,add
from reader import read

with fixture() as (s,db,c):
    audit,weekly,consent=map(module,('audit_digest','weekly_digest','consent_gate'))
    end=datetime(2026,2,1,tzinfo=timezone.utc)
    def check(now=end):
        before=c.serialize()
        got,=read(db,'digest-counts',now.strftime('%Y-%m-%dT%H:%M:%SZ'))
        assert before==c.serialize()
        expected={section.name:section.count for section in audit.digest(s,days=7,now=now).sections}
        assert got['audit']==expected,(got['audit'],expected)
        fields={section.name:section.count for section in weekly.digest(s,days=7,now=now).sections}
        assert got['weekly']=={k:fields[k] for k in ('memories written','lifecycle changes','maintenance actions','corrections recorded','beliefs retired')}
        return got
    assert check()['audit']['consent decisions'] is None
    consent.ensure_schema(s)
    assert check()['audit']['consent decisions']==0
    for i,offset in enumerate([-604801,-604800,-604799,-1,0,1]):
        mid=add(s,f'The map uses route number {i}.')
        stamp=(end+timedelta(seconds=offset)).isoformat()
        with c:
            c.execute("UPDATE memories SET created_at=?,valid_to=?,source_category='USER_CORRECTION' WHERE id=?",(stamp,stamp if i!=2 else None,mid))
            c.execute("INSERT INTO lifecycle_events(memory_id,from_state,to_state,reason,created_at) VALUES(?,'active','cold','fixture',?)",(mid,stamp))
            c.execute("INSERT INTO maintenance_log(action,details,dry_run,created_at) VALUES('test','{}',?,?)",(i%2,stamp))
        check()
    result=check()
    assert result['audit']['memories written']==5 and result['weekly']['memories written']==4
    assert result['weekly']['beliefs retired']==2
    for days in (-15,-7,1,7,9):check(end+timedelta(days=days))
    read(db,'digest-counts','not a timestamp',reject=True)
    print('Seven audit sections vs five weekly counts, missing consent and exact cutoff controls')
