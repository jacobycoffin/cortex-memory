"""Paired independent durability and importance policies; no capture or backfill."""
from dataclasses import asdict
from reader import Path, tempfile, isolate, read, json, subprocess
import os,sys

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'rubric.db'
    s=isolate(tmp)(db)
    db.chmod(0o600)
    from _cortex_bench_src import importance_rubric as imp, volatility as vol
    c=s._conn
    before=c.serialize()
    texts=['The violet lantern lights the walkway.', 'Maybe today', 'This week the port is 8100.',
           'Always use port 8100 today and never skip the convention.', 'Temporarily on call until Friday.',
           'Every summer during the school year and holidays.', 'Possibly in progress this session.',
           'Installed at the workshop for now.', 'The current semester ends in winter.']
    count=0
    for kind in [*imp.BASE_BY_KIND,'other']:
        for i,body in enumerate(texts):
            source=['USER_STATED','benchmark','user_correction'][i%3]
            args=dict(content=body,kind=kind,source=source,corroboration=i%4)
            want=dict(importance=asdict(imp.score(body,kind,source_category=source,corroboration=i%4)),
                      volatility=asdict(vol.classify(body,kind)))
            got=read(db,'write-rubric',json.dumps(args))
            assert got==json.loads(json.dumps([want])),(args,got,want)
            count+=1
    assert before==c.serialize()
    read(db,'write-rubric',json.dumps(dict(args,content='password='+'x'*32)),reject=True)
    def reports():
        expected=imp.distribution(s)
        assigned=vol.report(s)
        before=c.serialize()
        assert read(db,'importance-distribution')==[expected]
        assert read(db,'volatility-report')==[assigned]
        assert before==c.serialize()
        for script,lines in [('importance_rubric',[f"active {expected['active']}, mean {expected['mean']}, flat {expected['flat']}",*[f'  {k:<12} {v}' for k,v in expected['by_kind'].items()]]),
            ('volatility',[f"assigned {assigned['assigned']}: {assigned['counts']}",f"window multipliers: {assigned['multipliers']}"])]:
            env=dict(HOME=tmp,HERMES_HOME=tmp,CORTEX_HOME=tmp,CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0',PATH='')
            out=subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts'/(script+'.py'),'--db',db],env=env,text=True,timeout=8)
            assert out.splitlines()==lines
    reports()
    for i,body in enumerate(texts[:6]):
        kind=('semantic','episode','tool')[i%3]
        uid,fresh=s.add_memory(body,kind=kind,importance=0.5 if not i else 0.7,source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')
        assert fresh
        vol.assign(s,uid,body,kind=kind)
    reports()
    print(count,'paired importance and volatility assessments, empty and populated reports passed')
