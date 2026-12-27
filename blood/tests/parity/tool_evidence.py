"""Classify supplied outcomes; no execution, secrets, argv or automatic preference activation."""
from datetime import datetime,timedelta,timezone
import sqlite3
import sys
import os
from lifecycle import fixture,module,add,subprocess,json
from reader import Path,read
from refusal import samples

with fixture() as (s,db,c):
    tool,args,links,pref=map(module,('tooling','argument_memory','tool_links','tool_preference'))
    before=c.serialize()
    messages=['','normal','fatal: disk full','done\n error: invalid format','error - no such file',
              'permission denied','timed out','connection refused','timeout','Traceback: sample',
              'failed: network timeout','x'*1200+'\nerror: validation']
    messages+=[json.dumps({'success':True,'exit_code':n}) for n in (0,1,-1,True,False,'1')]
    messages+=[json.dumps({'error':e}) for e in ('',None,False,[],{},0,True,'invalid',{'detail':'dns'})]
    messages+=[json.dumps(x) for x in ({'ok':True,'returncode':3},{'ok':True,'output':'permission denied'},
               {'status':'FAILED'},{'isError':True},{'success':False,'ok':True})]
    for text in messages:
        failed=tool._looks_failed(text)
        got,=read(db,'tool-outcome',text)
        assert got==dict(failed=failed,error_type=tool._error_type(text) if failed else None),(text,got)
    for fragment in samples:
        read(db,'tool-outcome',fragment,reject=True)
    def command():
        got,=read(db,'command-evidence','chart')
        ref=args.recall(s,'chart')
        assert got=={k:len(getattr(ref,k)) for k in ('known_good','known_bad','mixed')},got
    def check():
        ref=pref.prefer(s,'map').as_dict()
        got,=read(db,'tool-choice','map')
        assert got=={k:ref[k] for k in got},(got,ref)
        return got['verdict']
    command()
    assert check()=='no_evidence'
    empty=read(db,'tool-links')
    assert c.serialize()==before
    assert empty==[links.report(s)]
    for flag,outcome in [('one','success'),('two','failure'),('three','success'),('three','failure'),('one','success')]:
        assert args.remember(s,'chart',['--mode',flag],outcome=outcome)['ok']
        command()
    at=datetime(2025,1,2,tzinfo=timezone.utc)
    labels=set()
    for i,k in enumerate(['alpha']*3+['beta']*3+['beta','alpha']+['beta']*3):
        outcome='failure' if i in (6,7) else 'success'
        pref.record_outcome(s,'map',k,outcome,at=at+timedelta(minutes=i))
        labels.add(check())
    assert labels=={'tie','preferred','no_validated_tool'}
    mids=[add(s,'The harbor compass uses the '+x+' chart.') for x in ('amber','blue')]
    for i,name in enumerate(('chart','chart','legend')):
        with c:
            c.execute('INSERT INTO tool_executions(execution_id,task_type,tool_name,argument_keys,success,created_at) VALUES(?,?,?,?,?,?)',
                      (str(i),'map',name,'[]',int(i!=1),at.isoformat()))
        assert links.link(s,mids[0],str(i),tool_name=name)['linked']
    assert links.link(s,mids[1],'2',tool_name='legend')['linked']
    expected=links.report(s)
    before=c.serialize()
    got,=read(db,'tool-links')
    assert got==expected,(got,expected)
    assert got['by_tool']['legend']['success_share']==2.0
    separate,=read(db,'tool-call-summary')
    assert separate['by_tool']['legend']==dict(links=2,calls=1,succeeded=1,success_share=1.0)
    assert separate['by_tool']['chart']==got['by_tool']['chart']
    other=db.parent/'script.db'
    target=sqlite3.connect(other)
    c.backup(target)
    target.close()
    out=subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/tool_links.py','--db',other],text=True)
    assert '4 link(s) across 2 memories and 2 tools' in out and '200.0% succeeded' in out,out
    assert before==c.serialize()
    print(len(messages),'tool outcomes, six argument histories, 12 preference states and duplicate-credit script control')
