"""Compare non-identifying edge-decay plan before/after Python apply and restore."""
from datetime import datetime, timezone, timedelta
import os
import sqlite3
import sys
import subprocess
from reader import Path, read, add, isolate, tempfile

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)/'fade.db'
    s = isolate(tmp)(path)
    path.chmod(0o600)
    from _cortex_bench_src import edge_decay
    conn = s._conn
    clock = datetime(2020,3,4,12,tzinfo=timezone.utc)
    def compare(at):
        before = conn.serialize()
        expected = edge_decay.report(s,at=at)
        expected.pop('steepest')
        plan = sorted(edge_decay.planned(s,at=at), key=lambda x:x.weight)
        expected['steepest_weights'] = [[x.base_weight,x.weight,x.idle_days] for x in plan[:5]]
        actual, = read(path,'edge-fade',at.isoformat())
        assert actual==expected,(actual,expected)
        assert conn.serialize()==before
        return actual
    compare(clock)
    root = add(s,'The project is stored in the harbor.')
    for index,days in enumerate((-1,0,0.1,0.2,1,60,120,240,360,720)):
        dest = add(s,f'The server uses the silver chart number {index}.')
        assert s.add_edge(root,dest,'related',evidence_type='manual',explanation='Synthetic edge')
        anchor = (clock-timedelta(days=days)).isoformat()
        with conn:
            assert conn.execute('UPDATE edges SET weight=?,last_reinforced_at=?,created_at=? WHERE (dst_id=? OR src_id=?)',
                         (0.4+index*0.04,anchor,anchor,dest,dest)).rowcount==1
    first = compare(clock)
    assert first['edges']==10 and first['would_fade']==7, first
    with conn:
        conn.execute("UPDATE edges SET last_reinforced_at='invalid' WHERE (dst_id=? OR src_id=?)",(dest,dest))
    compare(clock)
    edge_decay.apply(s,at=clock)
    assert compare(clock)!=first
    edge_decay.restore(s)
    assert compare(clock)==first
    actual = compare(datetime.now(timezone.utc).replace(microsecond=0))
    copy = Path(tmp)/'copy.db'
    target=sqlite3.connect(copy)
    conn.backup(target)
    target.close()
    script = Path(os.environ['CORTEX_SRC'])/'scripts/edge_decay.py'
    out = subprocess.check_output([sys.executable,'-B',script,'--db',copy],text=True)
    assert out.splitlines()[0]==(f"{actual['edges']} edges, {actual['would_fade']} stale beyond a half-life "
        f"(half-life {actual['half_life_days']:.0f}d, floor {actual['floor_ratio']}), {actual['evidence_rows']} evidence rows kept")
    s.close()
    print('Matched empty, threshold, malformed anchor, applied, restored and current edge plans; script counts only')
