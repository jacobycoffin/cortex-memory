"""Run the pinned lexical stdio workload unchanged against both processes."""
import json,os,sys,subprocess,tempfile
from pathlib import Path
from reader import ROOT,isolate

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    isolate(tmp)
    src=Path(os.environ['CORTEX_SRC'])
    (home/'cortex').symlink_to(src,target_is_directory=True)
    launcher=home/'native'
    launcher.write_text('''#!/bin/sh
set -eu
[ "$1" = -m ] && [ "$2" = cortex.mcp_server ] && [ "$#" = 2 ] || exit 2
exec "$PYTHON" -B "$TMPDIR/check_store.py"
''')
    launcher.chmod(0o700)
    inspect=home/'check_store.py'
    inspect.write_text("""import os,sqlite3,sys
from pathlib import Path
root=Path(os.environ['TMPDIR']).resolve()
home=Path(os.environ['CORTEX_HOME']).resolve()
assert home.parent==root and home.name.startswith('cortex-mcp-bench-')
db=home/'cortex.db'
assert not db.is_symlink() and db.stat().st_nlink==1
c=sqlite3.connect(db.as_uri()+'?mode=rw',uri=True)
rows=c.execute('SELECT approval_state,source_type,count(*) FROM memories GROUP BY 1,2').fetchall()
(root/'states.txt').write_text(str(rows))
assert rows==[('unreviewed','synthetic_benchmark',32)]
if os.environ['APPROVED']=='1':
    with c:c.execute(\"UPDATE memories SET approval_state='operator_approved'\")
c.close()
if os.environ['ARM']=='native':
    os.environ['CORTEX_BLOOD_DB']=str(db)
    os.execv(os.environ['NATIVE'],[os.environ['NATIVE'],'--mcp'])
os.execv(sys.executable,[sys.executable,'-B','-m','cortex.mcp_server'])
""")
    env=dict(PATH='',HOME=tmp,HERMES_HOME=tmp,TMPDIR=tmp,PYTHONDONTWRITEBYTECODE='1',PYTHONPATH=tmp,
        CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0',CORTEX_PRELOAD='0',CORTEX_MCP_QUIET='1',
        CORTEX_MODEL_DIR=tmp+'/missing',PYTHONHASHSEED='0',NATIVE=str(ROOT/'cortex-bin'))
    def run(arm,approved):
        env.update(PYTHON=sys.executable,ARM=arm,APPROVED=str(int(approved)))
        proc=subprocess.run([sys.executable,'-B',src/'scripts/benchmark_mcp.py','--size','32','--repetitions','16','--python',launcher],
            cwd=tmp,env=env,capture_output=True,text=True,timeout=45,umask=0o077)
        assert proc.returncode==0,proc.stderr[-500:]
        data=json.loads(proc.stdout)
        assert data['p95_ms']>=data['p50_ms']>0 and data['throughput_qps']>0
        assert not data['semantic'] and data['path']=='mcp_stdio'
        return data
    for approved in (False,True):
        reference=run('reference',approved)
        native=run('native',approved)
        print((home/'states.txt').read_text(),approved,reference,native)
        assert reference['synthetic_hit_at_6']==1.0
        assert native['synthetic_hit_at_6']==float(approved)
