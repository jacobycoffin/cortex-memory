"""Check parser status, pre-write rejection and decoded trace JSONL against cli.main."""
import contextlib,io,sys
from unittest.mock import patch
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as home:
    Store=isolate(home)
    from _cortex_bench_src import cli
    db=Path(home)/'port.db'
    store=Store(db);db.chmod(0o600)
    c=store._conn
    def native(*args):
        return subprocess.run([ROOT/'cortex-bin','--db='+str(db),*args],env=dict(PATH='',HOME=home),capture_output=True,text=True,timeout=10)
    def check(*args,fail=False):
        out=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory','--db='+str(db),*args]),contextlib.redirect_stdout(out),contextlib.redirect_stderr(io.StringIO()):
            try: rc=cli.main()
            except SystemExit as e: rc=e.code
        p=native(*args)
        assert p.returncode==rc==(2 if fail else 0),(args,p.returncode,rc)
        if fail:
            assert not p.stdout and not p.stderr
        else:
            parse=lambda s:[] if s=="\n" else list(map(json.loads,s.splitlines())) if '--jsonl' in args else json.loads(s)
            a,b=parse(p.stdout),parse(out.getvalue())
            if args[0]=='scoring-trend':
                from datetime import datetime
                for obj in (a,b): assert datetime.fromisoformat(obj.pop('generated_at')).tzinfo
            assert a==b,args
    for cmd in [('remember','--pin'),('remember','--kind=semantic'),('remember','--invalid'),('remember','--kind','--pin','text'),('search','--limit=bad','text'),('search','--limit'),('traces','--jsonl','--limit=bad')]:
        check(*cmd,fail=True)
    assert not c.execute('select 1 from memories').fetchone()
    assert not c.execute('select 1 from memory_write_decisions').fetchone()
    check('search','--limit=1','absentquartz')
    check('search','--limit=26','absentquartz')
    check('search','--limit=-3','--limit=+2','absentquartz')
    check('search','--limit=0','--limit=1','absentquartz')
    check('search','--limit=bad','--limit=1','absentquartz',fail=True)
    check('traces','--jsonl')
    for name in ('alpha','beta'):
        store.record_memory_trace_decision(task_id=name,session_id=None,goal='fixture',context_summary='catalog',task_type='general',recall_mode='default',retrieval_used=True,retrieval_reason='fixture',queries=['lantern'],candidate_memories=[dict(memory_id='fixture',selected=True)])
    for opts in [[],['--limit=1'],['--task-id=alpha'],['--summary','--limit','2'],['--task-id','missing']]:
        check('traces','--jsonl',*opts)
    check('write-decisions','--limit=3')
    check('scoring-trend','--weeks=1','--limit=2')
    def export(keys):
        return subprocess.run([ROOT/'cortex-bin','--db',db,'traces','--jsonl'],
            env=dict(PATH='',HOME=home,CORTEX_BLOOD_TRACE_REDACT=keys),capture_output=True,text=True,timeout=10)
    opts=json.dumps(['goal','queries','memory_id','private'])
    c.execute('update memory_trace_events set payload_json=? where task_id=?',
              (json.dumps(dict(keep=17,private='masked-one',nested=[dict(private=['masked-two'])])),'alpha'));c.commit()
    check('traces','--jsonl')
    baseline=native('traces','--jsonl').stdout
    def mask(obj):
        if isinstance(obj,list):return list(map(mask,obj))
        if isinstance(obj,dict):return {k:'[redacted]' if k in json.loads(opts) else mask(v) for k,v in obj.items()}
        return obj
    p=export(opts)
    assert p.returncode==0 and 'masked-' not in p.stdout and '[redacted]' in p.stdout
    assert list(map(json.loads,p.stdout.splitlines()))==[mask(json.loads(line)) for line in baseline.splitlines()]
    assert native('traces','--jsonl').stdout==baseline
    for invalid in ('{','[1]','["$.private"]','[""]'):
        p=export(invalid);assert p.returncode==2 and not p.stdout
    c.execute('update memory_trace_events set payload_json=? where task_id=?',
              ('{"private":"first","private":"second"}','alpha'));c.commit()
    p=export(opts);assert p.returncode==2 and not p.stdout
    assert json.loads(native('remember','--kind=semantic','--pin','The cedar workshop uses violet lanterns.').stdout)['created']
    c.execute('update memory_trace_events set payload_json=? where task_id=?',(json.dumps({'value':'sk'+'-'+'x'*32}),'alpha'));c.commit()
    p=native('traces','--jsonl');assert p.returncode==2 and not p.stdout and not p.stderr
    print('argument errors, equals flags, ordering, JSONL reattachment/selection, credential guard passed')
