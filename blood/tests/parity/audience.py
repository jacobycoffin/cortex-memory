"""Trusted launch context, never request arguments. Disposable v34 fixture."""
import json, subprocess
from reader import ROOT, Path, isolate, tempfile

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'resume.db'
    store = isolate(home)(db)
    from _cortex_bench_src.continuity import build
    db.chmod(0o600)
    c = store._conn
    body = 'The cedar workshop uses a violet lantern.'
    uid = store.add_memory(body, source_type='benchmark', source_category='TOOL_VERIFIED',
                           approval_state='operator_approved', storage_policy='explicit')[0]
    exe = ROOT/'cortex-bin'
    def env(channel, session):
        return dict(HOME=home, PATH='', CORTEX_BLOOD_WRITES='yes', CORTEX_BLOOD_RECEIPTS='yes',
                    CORTEX_BLOOD_CHANNEL=channel, CORTEX_BLOOD_SESSION=session)
    def cli(channel='amber', session='later', query='hello'):
        return json.loads(subprocess.check_output([exe,'--provider','cortex',db,query],
                                                  env=env(channel,session), timeout=10))
    def rpc(method, **params):
        p.stdin.write(json.dumps(dict(jsonrpc='2.0',id=1,method=method,params=params))+'\n')
        p.stdin.flush()
        return json.loads(p.stdout.readline())['result']
    def tool(name, **kw):
        return rpc('tools/call', name=name, arguments=dict(channel='blue',session='later',**kw))
    assert 'continuity' not in cli('') and 'continuity' not in cli('amber*')
    p = subprocess.Popen([exe,'--mcp','--provider','cortex',db],env=env('amber','old'),
                         text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        rpc('initialize')
        result = tool('memory_search',query='cedar workshop')['structuredContent']
        assert not result['continuity']['text'] and result['rows'][0]['id']==uid
        assert not tool('memory_feedback',query='M:'+uid[:8],outcome='used')['isError']
        assert 'continuity' not in tool('memory_search',query='hello')['structuredContent']
    finally:
        p.stdin.close()
        assert p.wait(timeout=8)==0
    assert [tuple(x) for x in c.execute('select event,blood_channel,session_id,query from access_log order by id')]==[
        ('retrieved','amber','old','cedar workshop'),('used','amber','old',None)]
    expected = build(store,current_session='later')
    assert body in expected and 'cedar workshop' in expected
    assert cli()['continuity']['text']==expected
    assert cli(session='old')['continuity'] is None
    c.execute("insert into access_log(memory_id,session_id,event,query,created_at) values(?,'old','used','legacy private',datetime('now'))",(uid,))
    c.commit()
    assert cli()['continuity']['text']==expected
    assert not cli('blue')['continuity']['text']
    assert cli('blue',query='cedar workshop')['rows'][0]['id']==uid
    for scope, allowed in [({'channel':'amber'},True),({'channel':'blue'},False),({'channel':'amber','other':'x'},False)]:
        c.execute('update memories set scope_json=? where id=?',(json.dumps(scope),uid))
        c.commit()
        assert cli()['continuity']['text']==(expected if allowed else '')
    c.execute("update memories set scope_json='{}',approval_state='unreviewed' where id=?",(uid,))
    c.commit()
    assert not cli()['continuity']['text']
    store.close()
    print('Scoped continuity: exact eligible Python block, trusted labels, forged arguments ignored, legacy, mixed scope and revocation withheld')
