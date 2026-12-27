"""Review dates and counts without touching assignment or acknowledgement state."""
from datetime import datetime, timedelta, timezone
import json
import os
import sqlite3
import subprocess
import sys
from reader import Path, isolate, read, tempfile

with tempfile.TemporaryDirectory() as tmp:
    db = Path(tmp)/'review.db'
    store = isolate(tmp)(db)
    db.chmod(0o600)
    from _cortex_bench_src import expiry_classes as expiry
    at = datetime(2000,1,31,12,13,14,tzinfo=timezone.utc)
    conn = store._conn
    before = conn.serialize()
    assert read(db,'expiry-summary',at.isoformat())==[dict(assigned=0,due=0,by_class={})]
    for stamp in ('2001-02-29T12:00:00+00:00', '2001-01-01T25:00:00+00:00', 'now'):
        for op in ('expiry-summary','edge-fade','decay-on','decay-off'):
            read(db,op,stamp,reject=True)
    count = 0
    for kind in ('identity','preference','procedure','procedural','commitment','correction','schema',
                 'episode','episodic','operational','tool','unknown','semantic','', ' TOOL '):
        for flow in ('','ephemeral','durable','seasonal',' Seasonal ','other'):
            label = expiry.classify(kind,flow)
            when = expiry.review_date(label,at=at)
            arg = json.dumps(dict(kind=kind,volatility=flow,at=at.isoformat()))
            assert read(db,'expiry-preview',arg)==[dict(expiry_class=label,review_after=when and when.isoformat())]
            count += 1
    assert conn.serialize()==before
    for i,kind in enumerate(('tool','identity','semantic','episode')):
        expiry.assign(store,'entry'+str(i),kind=kind,at=at)
    for days in (0,29,30,89,90,91):
        now = at+timedelta(days=days)
        expected = expiry.report(store,at=now)
        before = conn.serialize()
        assert read(db,'expiry-summary',now.isoformat())==[expected]
        assert conn.serialize()==before
    assert expiry.acknowledge(store,'entry0',at=now)
    assert expiry.acknowledge(store,'entry3',at=now,extend=False)
    expected = expiry.report(store,at=now)
    before = conn.serialize()
    assert read(db,'expiry-summary',now.isoformat())==[expected]
    copy = Path(tmp)/'script.db'
    target = sqlite3.connect(copy)
    conn.backup(target)
    target.close()
    out = subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/expiry_classes.py','--db',copy],text=True)
    current = expiry.report(store)
    assert out == f"{current['assigned']} assigned, {current['due']} due: {current['by_class']}\n"
    assert read(db,'expiry-summary',datetime.now(timezone.utc).replace(microsecond=0).isoformat())==[current]
    assert conn.serialize()==before
    store.close()
    print(count,'expiry classifications and review times, boundary counts, acknowledgement and script report matched')
