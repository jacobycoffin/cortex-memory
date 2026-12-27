"""Aggregate-only promotion/demotion, snapshots and caller-supplied block dedupe."""
from collections import Counter
from datetime import datetime, timedelta, timezone
import json
import os
import re
import sqlite3
import subprocess
import sys
from reader import Path, add, read, isolate, tempfile

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'core.db'
    s = isolate(home)(db)
    db.chmod(0o600)
    from _cortex_bench_src import core_block, core_diff, promotion
    conn = s._conn
    now = datetime.now(timezone.utc).replace(microsecond=0)
    before = conn.serialize()
    assert read(db,'core-history-counts','2')==[]
    assert read(db,'core-plan',now.isoformat())==[dict(members=0,candidates={},stale={})]
    assert conn.serialize()==before
    def compare(at):
        pending = Counter(x.promoted_by for x in promotion.candidates(s))
        stale = Counter(reason.split(' since')[0] for _,reason in promotion.stale_members(s,days=90,now=at))
        expected = dict(members=len(promotion.members(s)),candidates=pending,stale=stale)
        before = conn.serialize()
        got, = read(db,'core-plan',at.isoformat())
        assert got==expected,(got,expected)
        assert conn.serialize()==before
        return got
    ids = [add(s,f'The amber harbor uses the chart number {i}.') for i in range(10)]
    with conn:
        for i,mid in enumerate(ids):
            conn.execute('UPDATE memories SET pinned=?,used_count=?,confirmed_count=? WHERE id=?',
                         (int(i in (0,1,2)),i%5,i%3,mid))
    assert set(compare(now)['candidates'])=={'pin','use','confirmation'}
    old=now-timedelta(days=91)
    for i in (0,1,3,4,5):
        assert promotion.promote(s,ids[i],by='use',at=old.isoformat())
    with conn:
        conn.execute("UPDATE memories SET state='archived' WHERE id=?",(ids[0],))
        conn.execute('UPDATE memories SET last_used_at=? WHERE id=?',(now.isoformat(),ids[4]))
    promotion.touch_confirmations(s,[ids[5]],at=now.isoformat())
    for days in (0,89,90,91,182):
        compare(old+timedelta(days=days))
    stats=compare(now)
    assert stats['stale']=={'quiet':1,'memory is archived':1},stats
    for limit in (0,1,4,20):
        history=core_diff.history(s,limit=limit)
        assert history
        assert read(db,'core-history-counts',str(limit))==[[x.chars,len(x.memory_ids)] for x in history]
    before=conn.serialize()
    block='Core:\n- [M:12345678] project\n- [M:87654321] chart\n\nEnd.\n'
    for recalled in ([],['12345678-abc'],['87654321'],['12345678','87654321'],['1234']):
        for text in (block,block.replace('\n','\r\n'),'Plain text'):
            assert read(db,'core-dedupe',json.dumps([text,*recalled]))==[core_block.dedupe_against(text,set(recalled))]
    copy=Path(home)/'script.db'
    c=sqlite3.connect(copy)
    conn.backup(c)
    c.close()
    def script(name,*args):
        return subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts'/(name+'.py'),'--db',copy,*args],text=True).splitlines()
    for name,key,extra in [('core_promote','candidates',[]),('core_demote','stale',['--days','90'])]:
        lines=script(name,*extra)
        assert f'{key}: {sum(stats[key].values())}' in lines
        for code,n in stats[key].items():
            assert f'  {code}: {n}' in lines
    lines=script('core_diff','--history','4')
    assert [list(map(int,re.search(r'(\d+) chars\s+(\d+) memories',x).groups())) for x in lines]==read(db,'core-history-counts','4')
    assert conn.serialize()==before
    s.close()
    print('Core plans: pin/use/confirmation, 90-day boundaries, archived pin, 15 dedupe checks and three script aggregates')
