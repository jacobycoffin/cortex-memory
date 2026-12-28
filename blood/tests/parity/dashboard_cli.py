"""Two real loopback CLI processes, private disposable auth and matched Ctrl-C."""
import os, sys, http.client, socket, signal, secrets, selectors
from reader import Path, ROOT, isolate, add, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as home:
    folder=Path(home)
    Store=isolate(home)
    from _cortex_bench_src.dashboard_auth import DashboardAuth,SESSION_COOKIE
    (folder/'cortex').symlink_to(Path(os.environ['CORTEX_SRC']).resolve(),target_is_directory=True)
    db=folder/'sample.db'
    s=Store(db)
    db.chmod(0o600)
    uid=add(s,'The brass telescope uses a blue lens.')
    with s._conn:
        s._conn.execute("UPDATE memories SET approval_state='operator_approved' WHERE id=?", (uid,))
    expected=s.explain(uid)
    s.close()
    auth=DashboardAuth(folder/'dashboard-auth.json')
    auth.ensure('viewer',secrets.token_hex(24))
    cookie=auth.issue_session()
    token=secrets.token_hex(32)
    for arm in ('python','blood'):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        env=dict(HOME=home,PATH='',HERMES_HOME=home,CORTEX_HOME=home,CORTEX_DB=str(db),
                 PYTHONPATH=home,CORTEX_LIVE_DISCOVERY='0',CORTEX_MODEL_DIR=home+'/missing',
                 CORTEX_PYDEPS=home+'/missing',CORTEX_SEMANTIC_WEIGHT='0',CORTEX_PRELOAD='0',TMPDIR=home)
        if arm=='python':
            cmd=[sys.executable,'-B','-u','-m','cortex']
            headers={'Cookie':f'{SESSION_COOKIE}={cookie}'}
        else:
            cmd=[ROOT/'cortex-bin'];env['CORTEX_VIEW_TOKEN']=token
            headers={'Authorization':'Bearer '+token}
        cmd+=['--db',db,'dashboard','--port',str(port),'--no-open']
        p=subprocess.Popen(cmd,env=env,cwd=home,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            with selectors.DefaultSelector() as sel:
                sel.register(p.stdout,selectors.EVENT_READ)
                assert sel.select(10)
            assert f'http://127.0.0.1:{port}' in p.stdout.readline().decode(),arm
            for authorized in (False,True):
                conn=http.client.HTTPConnection('127.0.0.1',port,timeout=6)
                try:
                    conn.request('GET','/api/memory?id='+uid,headers=headers if authorized else {})
                    res=conn.getresponse()
                    assert res.status==(200 if authorized else 401),(arm,res.status)
                    body=res.read()
                    if authorized:assert json.loads(body)==expected,arm
                    else:assert b'telescope' not in body
                finally:conn.close()
            p.send_signal(signal.SIGINT)
            assert p.wait(timeout=8)==0,(arm,p.returncode)
        finally:
            if p.poll() is None:p.terminate();p.wait(timeout=5)
    print('paired dashboard --port --no-open: loopback URL, authenticated explanation, denial and SIGINT exit 0')
