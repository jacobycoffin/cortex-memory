"""Observe real CLI calls in paired fixtures. Never log arguments, payloads or environment.

The matrix records reachability only. Assertions in individual fixtures prove effects.
Requires Python 3.12+ for the non-invasive function return event.
"""
import hashlib, json, os, re, runpy, subprocess, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
CLI=Path(os.environ['CORTEX_SRC']).resolve()/'cli.py'
commands=json.loads((ROOT/'tests/parity/fixtures/cli_commands.json').read_text())['integrated_subsets']
flags={cmd:set() for cmd in commands}
for cmd,opts in re.findall(r'if op=="([a-z-]+)" \{ return (\[.*?\]) \}',(ROOT/'cli_options.blood').read_text()):
    flags[cmd].update(json.loads(opts))
flags['dashboard'].discard('--allow-review')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def observe(script,folder):
    release=digest(ROOT/'cortex-bin')
    code_hash=digest(script)
    seen=set()
    def note(arm,args,rc):
        if rc not in (0,1) or not isinstance(args,(list,tuple)) or len(args)<4 or args[1]!='--db':return
        cmd=args[3]
        if cmd not in flags or '--help' in args or '-h' in args:return
        opts=set()
        for arg in args[4:]:
            if arg=='--':break
            if isinstance(arg,str) and arg.partition('=')[0] in flags[cmd]:opts.add(arg.partition('=')[0])
        seen.add((arm,cmd,rc,tuple(sorted(opts))))
    def on_return(code,offset,value):
        if code.co_name=='main' and code.co_filename.endswith('/cli.py') and Path(code.co_filename).resolve()==CLI:
            note('python',sys.argv,value)
    original=subprocess.run
    def execute(*a,**kw):
        result=original(*a,**kw)
        argv=result.args
        if isinstance(argv,(list,tuple)) and argv and str(argv[0])==str(ROOT/'cortex-bin'):
            note('blood',argv,result.returncode)
        return result
    original_wait=subprocess.Popen.wait
    def wait(process,*a,**kw):
        rc=original_wait(process,*a,**kw)
        argv=process.args
        if script.stem=='dashboard_cli' and isinstance(argv,(list,tuple)):
            if str(argv[0])==str(ROOT/'cortex-bin'):note('blood',argv,rc)
            elif argv[:5]==[sys.executable,'-B','-u','-m','cortex']:note('python',argv[4:],rc)
        return rc
    m=sys.monitoring
    tool=4
    m.use_tool_id(tool,'offline CLI evidence')
    m.register_callback(tool,m.events.PY_RETURN,on_return)
    sys.path[0]=str(script.parent.resolve())
    sys.argv=[str(script)]
    try:
        subprocess.run=execute
        subprocess.Popen.wait=wait
        m.set_events(tool,m.events.PY_RETURN)
        runpy.run_path(str(script),run_name='__main__')
    finally:
        m.set_events(tool,0)
        m.free_tool_id(tool)
        subprocess.Popen.wait=original_wait
        subprocess.run=original
    assert digest(ROOT/'cortex-bin')==release and digest(script)==code_hash
    (folder/(script.stem+'.calls')).write_text(json.dumps(dict(release=release,fixture=code_hash,seen=sorted(seen))))


def summarize(folder):
    rows={cmd:dict(paired=[],unobserved_flags=sorted(flags[cmd])) for cmd in commands}
    for path in sorted(folder.glob('*.calls')):
        record=json.loads(path.read_text())
        assert record['release']==digest(ROOT/'cortex-bin') and record['fixture']==digest(ROOT/'tests/parity'/(path.stem+'.py'))
        data=record['seen']
        for arm,cmd,rc,opts in data:
            if arm!='python' or ['blood',cmd,rc,opts] not in data:continue
            row=rows[cmd]
            row['paired'].append(dict(fixture=path.stem,exit=rc,flags=opts))
            if rc==0:row['unobserved_flags']=sorted(set(row['unobserved_flags'])-set(opts))
    report={'binary_sha256':digest(ROOT/'cortex-bin'),'scope':'Same fixture, command, flag names and return code. Dashboard exits on SIGINT. See individual tests for values and effects. Not release acceptance.', 'commands':rows}
    (folder/'cli_evidence.json').write_text(json.dumps(report,indent=2)+'\n')
    missing=[cmd for cmd,row in rows.items() if not any(x['exit']==0 for x in row['paired'])]
    print('Observed zero exits on both arms:',len(rows)-len(missing),'of',len(rows),'; no paired zero exit:',missing)
    print('Flags without paired zero exits:',{k:v['unobserved_flags'] for k,v in rows.items() if v['unobserved_flags']})

    assert len(rows)==58 and not missing and not any(row['unobserved_flags'] for row in rows.values())

if __name__=='__main__':
    folder=Path(sys.argv[1])
    if len(sys.argv)>2:observe(Path(sys.argv[2]),folder)
    else:summarize(folder)
