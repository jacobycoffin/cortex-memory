"""Read-only rejection checks on disposable queues, no model interaction."""
from dataclasses import asdict
import json
import os
import sqlite3
import subprocess
import sys
from reader import Path, read, isolate, tempfile

with tempfile.TemporaryDirectory() as home:
    path = Path(home)/'rules.db'
    store = isolate(home)(path)
    path.chmod(0o600)
    from _cortex_bench_src import reject_learn as rules, dry_run
    body = 'The server runs on the harbor bridge every evening.'
    conn = store._conn
    before = conn.serialize()
    assert read(path,'rejection-summary') == read(path,'rejection-check',body) == []
    assert before == conn.serialize()
    mid, fresh = store.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',
        approval_state='operator_approved',storage_policy='explicit')
    assert fresh
    rid = rules.record(store,body,reason_code='ephemeral')
    rules.note_hit(store,rid)
    rules.record(store,body,reason_code='duplicate')
    cases = [body,body.upper(),body.replace('bridge','gate'), 'short', 'the server',
             'sand orange apple', 'v1.2 path/new red-blue harbor_signal']
    for i,(shared,total) in enumerate(((3,5),(4,7),(5,8),(7,8),(8,13),(10,16),(12,12))):
        words = [f'item{i}-{n}' for n in range(total)]
        rules.record(store,' '.join(words[:min(12,total)]),reason_code='trivial')
        cases.append(' '.join(words[:shared]+words[12:]))
    info = rules.report(store)
    before = conn.serialize()
    rows = read(path,'rejection-summary')
    assert {k:dict(rules=int(n),hits=int(h)) for k,n,h in rows}==info['by_reason']
    for text in cases:
        expected = rules.check(store,text)
        got = read(path,'rejection-check',text)
        assert got==([dict(**asdict(expected),description=expected.describe())] if expected else []),(text,got,expected)
    for source in ('USER_STATED','USER_CORRECTION','USER_IMPLICIT','USER_EXPLICIT','AGENT_INFERENCE','AGENT_PROPOSED'):
        expected = dry_run.project(store,body,source_category=source)
        rendered = dry_run.render(expected)
        expected['items'] = [asdict(x) for x in expected['items']]
        arg = json.dumps(dict(text=body,source=source,role='user'))
        got, = read(path,'dry-run',arg)
        assert got==dict(**expected,render=rendered),(source,got,expected)
        assert got['counts']=={'duplicate' if source.startswith('USER') else 'rejected_by_rule':1}
    other = Path(home)/'other.db'
    target = sqlite3.connect(other)
    conn.backup(target)
    target.close()
    script = Path(os.environ['CORTEX_SRC'])/'scripts/reject_learn.py'
    for text in (body,'sand orange apple',''):
        args = ['--check',text] if text else []
        result = subprocess.run([sys.executable,'-B',script,'--db',other,*args],capture_output=True,text=True)
        match = read(path,'rejection-check',text) if text else []
        if text:
            rendered = 'caught: '+match[0]['description'] if match else 'not covered by any rule'
        else:
            rendered = f"{sum(int(n) for _,n,_ in rows)} rules, {sum(int(h) for _,_,h in rows)} hits"
            rendered += ''.join(f'\n  {k:<16} rules={n} hits={h}' for k,n,h in rows)
        assert result.returncode==int(bool(match)) and result.stdout==rendered+'\n',result
    assert conn.serialize()==before
    rules.record(store,body,reason_code='ephemeral',reason_text='private operator annotation')
    read(path,'rejection-check',body,reject=True)
    read(path,'dry-run',arg,reject=True)
    store.close()
    print(len(cases),'paired checks, six source priorities, three script comparisons, unchanged counters; custom reasons refused')
