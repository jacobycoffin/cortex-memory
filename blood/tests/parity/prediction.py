"""Synthetic compare and named, eligible --against explanations. Never write."""
import json
import os
import sqlite3
import subprocess
import sys
from reader import Path, isolate, read, tempfile
from refusal import samples

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'predictions.db'
    s = isolate(home)(db)
    db.chmod(0o600)
    from _cortex_bench_src import prediction_error as pe
    stem = 'The amber harbor project bridge server runs on '
    cases = [('port 8100','port 8200'), ('localhost:8100','localhost:8200'),
             ('CT102:8100','CT102:8100'),('ct102','CT102'),('CT103','CT104'),
             ('bridge.example:5000','bridge.example:5100'),('VPS2','VPS3'),
             ('192.0.2.9','192.0.2.8'), ('port 9100','port 9100 or port 8300'),
             ('/srv/amber','/srv/blue'), ('/srv/amber','/srv/amber/'),
             ('4:31 PM','5:20 PM'),('December 5, 2025','December 6, 2025'),
             ('2020-04-01','2020-04-02'),('12:31','18:48'),('2.5','2.7'),
             ('CT123 port 5400','CT234 port 5500'),('port 456','PORT 456'),
             ('red','red port 4545'),('red','red'),('',''),
             ('r630 port 3100 at /data/abc','r630 port 3200 at /data/xyz'),
             ('harbor '*65+'port 8100','harbor '*65+'port 8200')]
    cases = [(stem+a,stem+b) for a,b in cases] + [('', ''),('a b','1234'),
        ('The green meadow is under the sun','A shuttle stops at the station at 9:00 PM'),
        ('port 80 blue','port 90 blue'),('port 80 blue red','port 90 special'),
        ('a port 80','a port 80 station silver lantern garden')]
    body = stem+'port 8100'
    mid, fresh = s.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',
        approval_state='operator_approved',storage_policy='explicit')
    assert fresh
    conn = s._conn
    before = conn.serialize()
    labels=set()
    for a,b in cases:
        expected = pe.compare(a,b).as_dict()
        got, = read(db,'compare-facts',json.dumps([a,b]))
        assert got==expected,(a,b,got,expected)
        labels.add(got['verdict'])
    assert labels=={'confirm','refine','novel','contradict'}
    other = Path(home)/'script.db'
    copy = sqlite3.connect(other)
    conn.backup(copy)
    copy.close()
    for observation in (body,stem+'port 8200',body+' at /srv/alpha','A shuttle stops at sunset.'):
        actual, = read(db,'judge-fact',json.dumps([mid,observation]))
        expected = pe.judge(s,mid,observation).as_dict()
        assert actual==expected,(actual,expected)
        script = Path(os.environ['CORTEX_SRC'])/'scripts/prediction_error.py'
        text = subprocess.check_output([sys.executable,'-B',script,'--db',other,'--against',mid,'--text',observation],text=True)
        assert actual['sentence']+'\n'==text
    for secret in samples:
        read(db,'compare-facts',json.dumps([body,secret]),reject=True)
    assert conn.serialize()==before
    arg=json.dumps([mid,body])
    with conn:
        conn.execute("UPDATE memories SET scope_json=json_object('channel','amber') WHERE id=?",(mid,))
    read(db,'judge-fact',arg,reject=True)
    with conn:
        conn.execute("UPDATE memories SET scope_json='{}' WHERE id=?",(mid,))
        conn.execute("UPDATE memory_recall_memberships SET revoked_at='2020-01-01' WHERE memory_id=?",(mid,))
    read(db,'judge-fact',arg,reject=True)
    s.close()
    print(len(cases),'paired slot comparisons, four CLI explanations, no writes, restricted and revoked roots refused')
