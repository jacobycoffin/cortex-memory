"""No model/endpoint calls. Compare the real scheduling gates and empty passes."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add
from unittest.mock import patch
import contextlib,io,os,sys
from datetime import datetime, timezone

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src import cli
    py=Path(tmp)/'oracle.db';bl=Path(tmp)/'native.db'
    stores=[Store(py),Store(bl)]
    bl.chmod(0o600);py.chmod(0o600)
    def pair(*args,**flags):
        env={'PATH':'','HOME':tmp,'HERMES_HOME':tmp,'CORTEX_HOME':tmp,'CORTEX_LIVE_DISCOVERY':'0',**flags}
        stream=io.StringIO()
        with patch.dict(os.environ,env,clear=True),patch.object(sys,'argv',['cortex','--db',str(py),*args]),contextlib.redirect_stdout(stream):
            assert cli.main()==0
        p=subprocess.run([ROOT/'cortex-bin','--db',bl,*args],env=env,capture_output=True,timeout=10)
        assert p.returncode==0,(args,stream.getvalue()[:1500])
        if '--quiet' in args:
            assert not stream.getvalue() and not p.stdout
            return
        got=json.loads(p.stdout);want=json.loads(stream.getvalue())
        for obj,store in zip((want,got),stores):
            if 'jev' in obj:assert len(obj['jev'].pop('run_ref'))==12
            report=obj.get('brain_mechanics',obj)
            if 'passes' in report:
                assert datetime.fromisoformat(report.pop('generated_at')).tzinfo
                for entry in report['passes'].values():
                    if 'result' in entry:
                        run=entry['result'].pop('run_id')
                        assert store._conn.execute("select status from adaptive_pruning_runs where run_id=?",(run,)).fetchone()[0]=='completed'
                    if entry.get('last_completed_at'):assert datetime.fromisoformat(entry.pop('last_completed_at')).tzinfo
        assert want==got,(want,got)
    # No provider access: explicitly disabled, no endpoint or credentials.
    for path in (bl,py):
        subprocess.run([ROOT/'cortex-bin','--write-db',path,'stage','queued','The brass telescope uses a blue lens.'],env={'HOME':tmp,'PATH':''},capture_output=True,check=True,timeout=8)
    modes=['--link-orphans','--schemas','--tune-weights','--prune','--consolidate','--reconsolidate']
    state=stores[1]._conn.serialize()
    for mode in modes:
        pair('auto-judge',mode,CORTEX_AUTO_JUDGE_ENABLED='0')
        pair('auto-judge','--quiet',mode,mode,CORTEX_AUTO_JUDGE_ENABLED='0')
    pair('auto-judge','--prune','--apply-pruning',CORTEX_AUTO_JUDGE_ENABLED='0',CORTEX_AUTO_JUDGE_PRUNE_THRESHOLD='0.42')
    pair('auto-judge','--apply-consolidation','--consolidate',CORTEX_AUTO_JUDGE_ENABLED='0')
    pair('auto-judge','--schemas',CORTEX_AUTO_JUDGE_ENABLED='0',CORTEX_AUTO_JUDGE_SCHEMA_MIN_CLUSTER='18')
    pair('auto-judge','--tune-weights',CORTEX_AUTO_JUDGE_ENABLED='0',CORTEX_AUTO_JUDGE_WEIGHT_AUDIT_DAYS='0')
    pair('auto-judge','--reconsolidation-task-id=one','--reconsolidate','--reconsolidation-task-id','two',CORTEX_AUTO_JUDGE_ENABLED='0',CORTEX_LABILITY_WINDOW_MINUTES='2880')
    for mode,key in [('--tune-weights','CORTEX_AUTO_JUDGE_WEIGHT_AUDIT_DAYS'),
                     ('--schemas','CORTEX_AUTO_JUDGE_SCHEMA_MIN_CLUSTER'),
                     ('--reconsolidate','CORTEX_LABILITY_WINDOW_MINUTES'),
                     ('--prune','CORTEX_AUTO_JUDGE_PRUNE_MAX_PER_RUN')]:
        for value in ('-9',' +0_5 ', '9'*80):
            pair('auto-judge',mode,CORTEX_AUTO_JUDGE_ENABLED='0',**{key:value})
    for value in ('-0.25','1.25',' 0.125 '):
        pair('auto-judge','--prune',CORTEX_AUTO_JUDGE_ENABLED='0',CORTEX_AUTO_JUDGE_PRUNE_THRESHOLD=value)
    for opts in [('--apply-pruning',),('--apply-consolidation',),('--prune','--schemas'),('--apply-pruning','--consolidate')]:
        with patch.dict(os.environ,{'HOME':tmp,'CORTEX_AUTO_JUDGE_ENABLED':'0'},clear=True),patch.object(sys,'argv',['cortex','--db',str(py),'auto-judge',*opts]),contextlib.redirect_stderr(io.StringIO()):
            try:cli.main()
            except SystemExit as e:assert e.code==2
            else:raise AssertionError(opts)
        result=subprocess.run([ROOT/'cortex-bin','--db',bl,'auto-judge',*opts],env={'HOME':tmp,'PATH':''},capture_output=True,timeout=8)
        assert result.returncode==2 and not result.stdout
    assert stores[1]._conn.serialize()==state
    for store in stores:
        assert store._conn.execute("select status from memory_creation_proposals where proposal_id='queued'").fetchone()[0]=='pending'
    print('32 disabled selector comparisons and four invalid combinations, pending queue unchanged')
    # Restore the original empty-queue control before testing scheduler gates.
    for store in stores:
        with store._conn as conn:
            conn.execute("delete from memory_creation_proposals where proposal_id='queued'")
    pair('auto-judge');pair('auto-judge','--quiet')
    pair('auto-judge',CORTEX_AUTO_JUDGE_ENABLED='1',CORTEX_AUTO_JUDGE_LINKS_ENABLED='yes')
    pair('brain-mechanics','--quiet')
    pair('brain-mechanics',CORTEX_AUTO_JUDGE_SCHEMAS='1')
    for store in stores:
        store._conn.execute("insert into meta values('brain_mechanics:weights:claimed_at',?)",(datetime.now(timezone.utc).isoformat(),));store._conn.commit()
    pair('brain-mechanics',CORTEX_AUTO_JUDGE_TUNE_WEIGHTS='1',CORTEX_AUTO_JUDGE_PRUNE='1')
    pair('brain-mechanics',CORTEX_AUTO_JUDGE_PRUNE='1')
    local=stores[1]
    uid=add(local,'The windmill uses a steel crank.')
    local._conn.execute("update memories set approval_state='operator_approved',importance=.01,confidence=.01,created_at='2001-01-01',updated_at='2001-01-01' where id=?",(uid,))
    local._conn.execute("update meta set value='2000-01-01' where key='brain_mechanics:pruning:completed_at'")
    local._conn.commit()
    negative=subprocess.run([ROOT/'cortex-bin','--db',bl,'brain-mechanics'],capture_output=True,
        env={'PATH':'','HOME':tmp,'CORTEX_AUTO_JUDGE_PRUNE':'yes','CORTEX_AUTO_JUDGE_PRUNE_THRESHOLD':'1'})
    assert negative.returncode==2 and not negative.stdout
    assert local._conn.execute("select value from meta where key='brain_mechanics:pruning:completed_at'").fetchone()[0]=='2000-01-01'
    for store in stores:
        assert store._conn.execute('select count(*) from adaptive_pruning_runs').fetchone()[0]==1
        store.close()
    print('disabled, quiet, empty admission, awaiting Sleep, running, shadow pruning, not-due passed')
