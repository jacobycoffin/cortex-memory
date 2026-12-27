"""Read-only confidence and age calculations on a supplied disposable store."""
from datetime import datetime,timedelta,timezone
from lifecycle import fixture,module,add
from reader import read

with fixture() as (s,db,c):
    phrase,voice,stale,watch=map(module,('confidence_phrasing','voice_summary','staleness_prompts','watch_surface'))
    start=datetime(2025,1,1,tzinfo=timezone.utc)
    def bands():
        before=c.serialize()
        got,=read(db,'confidence-summary')
        values=[x[0] for x in c.execute("SELECT confidence FROM memories WHERE state<>'archived' ORDER BY created_at DESC LIMIT 2000")]
        assert got==dict(floors=[v.floor for v in phrase.bands(s)],sure=voice.sure_threshold(values)),got
        assert c.serialize()==before
    def age(at):
        before=c.serialize()
        got,=read(db,'refresh-pressure',at.strftime('%Y-%m-%dT%H:%M:%SZ'))
        assert c.serialize()==before
        data=[dict(row) for row in c.execute("SELECT * FROM memories WHERE state<>'archived'")]
        due=stale.due(s,now=at)
        glance=watch.glance(s,now=at)
        expected=dict(examined=due.examined,stale=due.stale,age_hours=glance.age_hours,fresh=glance.fresh,
            max_priority=max((stale.priority(row,now=at) for row in data),default=0))
        assert got==expected,(got,expected)
    bands()
    age(start)
    kinds=list(phrase.STALE_AFTER_DAYS)+['unknown']
    for i,value in enumerate([.78,.78,.79,.8,.78,.1,.93,.99,.2,.1,.1,.23,.95,.97,.52,.67,.17,.18,.08,.09,.84]):
        mid=add(s,f'The map requires station number {i} during calibration.')
        with c:
            c.execute('UPDATE memories SET kind=?,confidence=?,used_count=?,retrieved_count=?,created_at=?,observed_at=? WHERE id=?',
                (kinds[i%len(kinds)],value,i%5,i%3,start.isoformat(),(start+timedelta(days=i%3)).isoformat() if i%2 else "",mid))
        bands()
    for hours in (0,72,72.1,73):age(start+timedelta(hours=hours))
    for window in sorted(set(phrase.STALE_AFTER_DAYS.values())):
        for delta in (0,1,3):age(start+timedelta(days=window+delta))
    with c:c.execute("UPDATE memories SET state='archived' WHERE confidence<0.5")
    bands()
    age(start+timedelta(days=4000))
    read(db,'refresh-pressure','2025-02-30T00:00:00Z',reject=True)
    print('Paired voice thresholds and confidence bands including ties; six refresh windows, unknown kind and watch freshness')
