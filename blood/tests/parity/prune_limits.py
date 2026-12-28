"""Only the missing-credential failure path. Never supply a reply."""
import contextlib,io,os,socket,sys
from unittest.mock import patch
from lifecycle import fixture,module,add,ROOT,subprocess

with fixture() as (s,db,c):
    ref = type(s)(db.parent/'other.db')
    for i in range(4):
        add(s, f'The red pavilion uses wooden shutter number {i}.')
    with c:
        c.execute("update memories set approval_state='operator_approved',importance=.1,confidence=.3,created_at='2000-01-01',updated_at='2000-01-01'")
    c.backup(ref._conn)
    cli=module('cli')
    err=module('autojudge').AutoJudgeError
    args=['auto-judge','--prune','--quiet']
    for run,cap,expected in [('50','2',2),('1','12',1),('-2','12',1),(' +0_3 ','12',3)]:
        env=dict(HOME=str(db.parent),HERMES_HOME=str(db.parent),CORTEX_HOME=str(db.parent),PATH='',
                 CORTEX_LIVE_DISCOVERY='0',CORTEX_AUTO_JUDGE_ENABLED='1',CORTEX_AUTO_JUDGE_MAX_PROPOSALS=cap,
                 CORTEX_AUTO_JUDGE_PRUNE_MAX_PER_RUN=run,CORTEX_SEMANTIC_WEIGHT='0')
        with patch.dict(os.environ,env,clear=True),patch.object(sys,'argv',['cortex','--db',str(db.parent/'other.db'),*args]), \
             patch.object(socket,'socket',side_effect=AssertionError('offline')),contextlib.redirect_stdout(io.StringIO()):
            try:
                cli.main()
            except err as exc:
                assert 'credential' in str(exc)
            else:
                raise AssertionError('missing credentials must fail')
        r=subprocess.run([ROOT/'cortex-bin','--db',db,*args],env=env,capture_output=True,timeout=8)
        assert r.returncode==2 and not r.stdout
        for conn in (c,ref._conn):
            row=conn.execute('select candidate_count,status,judgment_count,applied_count from adaptive_pruning_runs order by rowid desc limit 1').fetchone()
            assert tuple(row)==(expected,'failed',0,0),tuple(row)
            assert not conn.execute('select * from adaptive_pruning_decisions').fetchall()
    ref.close()
    print('PASS: missing-credential ledger honors request and proposal limits without decisions')
