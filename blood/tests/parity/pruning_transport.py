"""Negative control: the pinned CLI requests chat even with admission set to Jev.
No credentials, discovery, network or constructed provider responses.
"""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add
from unittest.mock import patch
import contextlib, io, os, socket, sys

with tempfile.TemporaryDirectory() as home:
    Store=isolate(home)
    from _cortex_bench_src import cli, relevance_pruning as pruning
    from _cortex_bench_src.autojudge import AutoJudgeError
    record=json.loads((ROOT/'tests/parity/fixtures/jev-birchport/exchange.json').read_bytes())
    py,bl=Path(home)/'python.db', Path(home)/'native.db'
    source,local=Store(py),Store(bl)
    for db in (py,bl): db.chmod(0o600)
    uid=add(source,record['candidate']['memory']['content'])
    with source._conn as conn:
        conn.execute("update memories set importance=0.1,confidence=0.3,approval_state='operator_approved',created_at=datetime('now','-8000 days'),updated_at=datetime('now','-8000 days')")
    conn.backup(local._conn)
    args=['auto-judge','--prune']
    env=dict(HOME=home,HERMES_HOME=home,CORTEX_HOME=home,CORTEX_LIVE_DISCOVERY='0',PATH='',
             CORTEX_AUTO_JUDGE_ENABLED='1',CORTEX_AUTO_JUDGE_ENGINE='jev',CORTEX_SEMANTIC_WEIGHT='0')
    with patch.dict(os.environ,env,clear=True),patch.object(sys,'argv',['cortex','--db',str(py),*args]), \
            patch.object(socket,'socket',side_effect=AssertionError('no transport')), \
            patch.object(pruning,'_post_chat',side_effect=AssertionError('no chat')), \
            patch.object(pruning.jev,'judge_pruning_candidate',side_effect=AssertionError('no Jev')), \
            contextlib.redirect_stdout(io.StringIO()) as stream:
        try: cli.main()
        except AutoJudgeError as exc: assert 'credential' in str(exc)
        else: raise AssertionError('uncredentialed chat should fail')
    assert not stream.getvalue()
    run,=conn.execute('select mode,status,error,candidate_count,judgment_count,applied_count from adaptive_pruning_runs')
    assert tuple(run)==('shadow','failed','configured credential is unavailable',1,0,0),tuple(run)
    before=local._conn.serialize()
    for override in ('CORTEX_BRAIN_MECHANICS_ENDPOINT','CORTEX_BRAIN_MECHANICS_API_KEY_ENV',
                     'CORTEX_AUTO_JUDGE_ENDPOINT','CORTEX_AUTO_JUDGE_CREDENTIAL_FILE',
                     'CORTEX_AUTO_JUDGE_API_KEY_ENV','OPENROUTER_API_KEY'):
        unsupported=subprocess.run([ROOT/'cortex-bin','--db',bl,*args],
            env={**env,override:'synthetic'},capture_output=True,timeout=8)
        assert unsupported.returncode==2 and not unsupported.stdout
        assert local._conn.serialize()==before
    with local._conn as db:
        db.execute("create trigger deny before insert on adaptive_pruning_runs begin select raise(abort,'deny'); end")
    blocked=local._conn.serialize()
    result=subprocess.run([ROOT/'cortex-bin','--db',bl,*args],env=env,capture_output=True,timeout=8)
    assert result.returncode==2 and not result.stdout and local._conn.serialize()==blocked
    with local._conn as db: db.execute('drop trigger deny')
    refused=subprocess.run([ROOT/'cortex-bin','--db',bl,*args],env=env,capture_output=True,timeout=8)
    assert refused.returncode==2 and not refused.stdout
    rows=[]
    for c in (conn,local._conn):
        row,=c.execute('select * from adaptive_pruning_runs')
        fields=dict(row)
        assert fields.pop('run_id') and fields.pop('started_at') and fields.pop('completed_at')
        rows.append(fields)
        assert c.execute('select count(*) from adaptive_pruning_decisions').fetchone()[0]==0
        assert c.execute('select state from memories where id=?',(uid,)).fetchone()[0]=='active'
    assert rows[0]==rows[1],rows
    try: pruning._parse_pruning_decisions(record['response'],{uid})
    except AutoJudgeError: pass
    else: raise AssertionError('Jev wire response is not chat')
    source.close();local.close()
    print('PASS: both record one failed default chat run. Neither acts; Jev reply rejected by pinned chat parser.')
