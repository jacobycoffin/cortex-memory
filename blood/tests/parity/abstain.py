"""Distinguish the policy guard from the raw shadow score cutoff."""
from reader import add, read, isolate, Path, tempfile, json, subprocess
from types import SimpleNamespace
import os
import sys

with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    from _cortex_bench_src import abstention, abstention_ledger as ledger
    path = Path(home)/'shadow.db'
    store = Store(path)
    path.chmod(0o600)
    conn = store._conn
    checks = 0
    def summary(days):
        global checks
        before = conn.execute('pragma data_version').fetchone()[0]
        target = ledger.summary(store,days=days)
        actual, = read(path,'abstention-summary',str(days))
        assert actual == target, (actual,target)
        script = Path(os.environ['CORTEX_SRC'])/'scripts/abstention_ledger_report.py'
        report = subprocess.check_output([sys.executable,'-B',script,'--db',path,'--days',str(days)],
            text=True,env=dict(PATH='',HOME=home,HERMES_HOME=home,CORTEX_LIVE_DISCOVERY='0'), timeout=8)
        assert report.splitlines()[:5] == [f'window: last {days} days',f"turns recorded      {actual['turns']}",
            f"would have abstained {actual['would_abstain']}",f"actually abstained   {actual['abstained']}",
            f"would-abstain precision {actual['would_abstain_precision']:.3f} ({actual['would_abstain_then_used']} of the withheld memories were later used)"]
        assert conn.execute('pragma data_version').fetchone()[0] == before
        checks += 1
        return actual
    assert not summary(30)['turns']
    uid = add(store, 'The brass lantern hangs on a hook.')
    second = add(store, 'A second lamp is on the counter.')
    for i,(score,threshold,mid) in enumerate([(0.1,0.55,uid),(0.8,0.8,uid),(0.4,0.5,second),(0.2,0.3,None)]):
        assert ledger.record(store, f'turn{i}', top_score=score, threshold=threshold, top_memory_id=mid, abstained=i==2)
    conn.execute("update abstention_ledger set created_at=datetime('now','-10 days') where task_id='turn3'")
    conn.commit()
    assert summary(30)['would_abstain']==3
    assert summary(7)['would_abstain']==2
    for mid,event,delta in [(uid,'retrieved','+1 hour'),(second,'used','-1 hour'),(uid,'used','+1 hour'),(uid,'used','+2 hours')]:
        conn.execute("insert into access_log(memory_id,event,created_at) values(?,?,datetime('now',?))",(mid,event,delta))
        conn.commit()
        assert summary(30)['would_abstain_then_used']==int(event=='used' and mid==uid)
    read(path,'abstention-summary','-1',reject=True)
    defaults = dict(count=2,minimum=1,enabled=True,threshold=0.55,score=0.54,pinned=False,use_boost=0.0,stability=0.0,negative_cue=0)
    cases = [('disabled',dict(enabled=False)),('low_threshold',dict(threshold=0.05)),('empty',dict(count=0)),
        ('insufficient',dict(minimum=3)),('pinned',dict(pinned=True,use_boost=0.2)),('used',dict(use_boost=0.3,stability=0.1)),
        ('corroborated',dict(stability=0.1,negative_cue=1)),('demoted',dict(negative_cue=1)),('below',dict(minimum=-2)),
        ('above_or_equal',dict(score=0.55)),('above_or_equal',dict(score=0.56))]
    for name, changes in cases:
        x = dict(defaults, **changes)
        top = SimpleNamespace(memory={'pinned':x['pinned']},components=x,score=x['score'])
        decision, reason = abstention.should_abstain([top]*x['count'],threshold=x['threshold'] if x['enabled'] else None,min_results=x['minimum'])
        assert read(path,'abstention-check',json.dumps(x))==[dict(guard=name,abstain=decision)], reason
    store.close()
    print(len(cases),'guard decisions and',checks,'ledger summaries vs module and script; no policy activation')
