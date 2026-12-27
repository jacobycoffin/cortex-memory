"""Pinned episode retention report on caller-clocked synthetic states."""
from datetime import datetime, timedelta, timezone
import math
import os
from reader import add, Path, read, isolate, tempfile

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)/'decay.db'
    s = isolate(tmp)(path)
    path.chmod(0o600)
    from _cortex_bench_src import decay
    os.environ.pop('CORTEX_DECAY_HALF_LIFE_DAYS',None)
    clock = datetime(2025,9,1,tzinfo=timezone.utc)
    conn = s._conn
    def check(when):
        before = conn.serialize()
        for enabled in (False,True):
            os.environ['CORTEX_DECAY']='1' if enabled else '0'
            expected = decay.describe(s,at=when)
            actual, = read(path,'decay-on' if enabled else 'decay-off',when.isoformat())
            if expected['median_strength'] is not None:
                assert math.isclose(actual.pop('median_strength'),expected.pop('median_strength'),abs_tol=1e-12)
            for a,b in zip(actual.pop('weakest'),expected.pop('weakest'),strict=True):
                assert math.isclose(a,b,abs_tol=1e-12)
            assert actual==expected,(actual,expected)
        assert conn.serialize()==before
    check(clock)
    for i in range(18):
        uid = add(s,f'The harbor project uses map number {i}.')
        with conn:
            conn.execute('UPDATE memories SET kind=?,state=?,created_at=?,last_used_at=?,last_helpful_at=?,confirmed_count=?,validated_count=?,success_count=?,used_count=? WHERE id=?',
                ('semantic' if i==17 else ('episode' if i%2 else 'episodic'),
                 'archived' if i==16 else ('cold' if i%3 else 'active'),
                 (clock-timedelta(days=i*14)).isoformat(),clock.isoformat() if i==4 else None,
                 (clock-timedelta(days=3)).isoformat() if i in (4,5) else None,
                 i%3,i%2,i%4,i%5,uid))
        if i in (0,1,5,17): check(clock)
    for days in (-365,14,60,540,4000):
        check(clock+timedelta(days=days))
    s.close()
    print('20 paired decay reports, including upper median, floor, status and reinforcement controls')
