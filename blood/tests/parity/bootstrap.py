"""Execute the unmodified pinned module entry and smoke client on private stores."""
import os, sys, shlex
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as tmp:
    src=Path(os.environ['CORTEX_SRC']).resolve()
    home=Path(tmp)
    Store=isolate(tmp)
    (home/'cortex').symlink_to(src,target_is_directory=True)
    exe=ROOT/'cortex-bin'
    db=home/'synthetic.db'
    store=Store(db);db.chmod(0o600)
    env=dict(HOME=tmp,HERMES_HOME=tmp,CORTEX_HOME=tmp,CORTEX_DB=str(db),PYTHONPATH=tmp,
             CORTEX_LIVE_DISCOVERY='0',CORTEX_MODEL_DIR=tmp+'/missing',CORTEX_SEMANTIC_WEIGHT='0',
             CORTEX_PRELOAD='0',CORTEX_PYDEPS=tmp+'/missing',TMPDIR=tmp,PATH='',PYTHONDONTWRITEBYTECODE='1')
    def run(cmd,**extra):
        return subprocess.run(cmd,env=dict(env,**extra),cwd=home,text=True,capture_output=True,timeout=30)
    for args,rc in [(('audit',),0),(('review','list'),0),(('search','turbine'),0),(('search','--limit','bad'),2),(('invalid-command',),2)]:
        pair=[run([*prefix,'--db',db,*args]) for prefix in ([sys.executable,'-B','-m','cortex'],[exe])]
        assert all(p.returncode==rc for p in pair),[(p.returncode,p.stderr[:300]) for p in pair]
        if not rc:assert json.loads(pair[0].stdout)==json.loads(pair[1].stdout)
        else:assert not any(p.stdout for p in pair)
    # The pinned client passes '-m cortex.mcp_server' to --python. Only the
    # test launcher translates these two arguments, never messages or output.
    launcher=home/'native'
    launcher.write_text('#!/bin/sh\n[ "$#" = 2 ] && [ "$1" = -m ] && [ "$2" = cortex.mcp_server ] || exit 2\nexec '+shlex.quote(str(exe))+' --mcp\n')
    launcher.chmod(0o700)
    for python in [sys.executable,launcher]:
        result=run([sys.executable,'-B',src/'scripts/mcp_smoke_test.py','--python',python],
                   CORTEX_DB=str(home/'oracle.db'),CORTEX_BLOOD_DB=str(db),CORTEX_BLOOD_WRITES='yes')
        assert result.returncode==0 and 'PASS: all Cortex MCP tools' in result.stdout,(result.stdout[-500:],result.stderr[-500:])
    assert [tuple(row) for row in store._conn.execute('SELECT kind,state FROM memories')]==[('operational','archived')]
    store.close()
    print('Module exits, JSON and unmodified stdio smoke client matched on Python and native servers')
