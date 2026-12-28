"""Authenticated ephemeral loopback HTTP: compare the full pulse JSON, not page HTML."""
import http.client
import os,sys
import secrets
import socket
import time
from contextlib import ExitStack
from datetime import datetime,timedelta,timezone
from lifecycle import fixture,add,module,subprocess,json
from reader import ROOT

with fixture() as (s,db,c), ExitStack() as stack:
    home=db.parent
    auth_path=home/'auth.json'
    auth=module('dashboard_auth').DashboardAuth(auth_path)
    auth.ensure('viewer',secrets.token_urlsafe(28),must_change=False)
    session=auth.issue_session()
    bearer=secrets.token_hex(32)
    assets=home/'empty'
    assets.mkdir()
    (assets/'dashboard.html').write_text('<!doctype html><title>offline fixture</title>')
    def bind():
        sock=socket.socket()
        sock.bind(('127.0.0.1',0))
        return sock
    # Reserve a non-listening upstream so the oracle cannot proxy to another service.
    reserved=stack.enter_context(bind())
    upstream=reserved.getsockname()[1]
    ports=[]
    def stop(p):
        p.terminate()
        p.wait(timeout=8)
    for name in ('cortex-http','cortex-rs','blood'):
        with bind() as sock:
            port=sock.getsockname()[1]
        env=dict(PATH='',HOME=str(home),HERMES_HOME=str(home))
        if name=='blood':
            env.update(CORTEX_VIEW_TOKEN=bearer)
            cmd=[ROOT/'cortex-bin','--db',db,'dashboard','--port',str(port),'--no-open']
        else:
            env.update(CORTEX_DASHBOARD_AUTH_FILE=str(auth_path),CORTEX_PYTHON_UPSTREAM=f'http://127.0.0.1:{upstream}')
            cmd=[ROOT/'.blood/rust-target/debug'/name,'serve','--db',db,'--bind',f'127.0.0.1:{port}','--assets',assets]
        p=subprocess.Popen(cmd,env=env,cwd=home,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        stack.callback(stop,p)
        ports.append((port,name))
        deadline=time.monotonic()+8
        while True:
            assert p.poll() is None,(name,p.returncode)
            try:
                conn=http.client.HTTPConnection('127.0.0.1',port,timeout=3)
                conn.request('GET','/api/pulse')
                res=conn.getresponse()
                res.read()
                assert res.status==401,(name,res.status)
                break
            except ConnectionRefusedError:
                if time.monotonic()>deadline: raise
                time.sleep(0.04)
            finally:
                conn.close()
    count=0
    def compare(query):
        global count
        before=c.serialize()
        values=[]
        for port,name in ports:
            headers={'Authorization':'Bearer '+bearer} if name=='blood' else {'Cookie':'cortex_session='+session}
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
            try:
                conn.request('GET','/api/pulse'+query,headers=headers)
                res=conn.getresponse()
                data=res.read()
                assert res.status==200 and res.getheader('Cache-Control')=='no-store',(name,res.status)
                assert b'lantern' not in data and bearer.encode() not in data and session.encode() not in data
                values.append(json.loads(data))
            finally:
                conn.close()
        assert values[0]==values[1]==values[2],(query,[len(x['buckets']) for x in values],[x['status'] for x in values])
        assert before==c.serialize()
        count+=1
    # Startup assets contain no stored text. Rust delegates snapshots to an
    # upstream; the native viewer instead owns the authenticated local route.
    for port,name in ports:
        for route in ('/','/api/snapshot'):
            # Allow the Rust upstream's five-second timeout to return its 503.
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=10)
            try:
                headers={'Authorization':'Bearer '+bearer} if name=='blood' else {'Cookie':'cortex_session='+session}
                conn.request('GET',route,headers=headers)
                res=conn.getresponse()
                data=res.read()
                assert res.getheader('Cache-Control')=='no-store'
                assert session.encode() not in data and bearer.encode() not in data
                if route=='/':
                    assert res.status==200 and res.getheader('Content-Type').startswith('text/html')
                elif name=='blood':
                    assert res.status==200 and json.loads(data)['memories']==[]
                else:
                    assert res.status==503 and json.loads(data)['error']=='snapshot unavailable'
            finally:
                conn.close()
    compare('')
    mid=add(s,'The harbor uses the lantern.')
    with c:
        c.execute("UPDATE memories SET approval_state='operator_approved' WHERE id=?", (mid,))
    clock=datetime.now(timezone.utc).replace(microsecond=0)
    with c:
        c.execute("INSERT INTO access_log(memory_id,event,created_at) VALUES(?,'retrieved',?)",(mid,clock.isoformat()))
        for i in range(10):
            c.execute('INSERT INTO usage_records(usage_id,task_id,memory_id,created_at,used) VALUES(?,?,?,?,?)',
                      (str(i),str(i//2),mid,(clock-timedelta(hours=i)).isoformat(),int(i%3==0)))
        c.execute("INSERT INTO sleep_runs(run_id,mode,status,cutoff_at,started_at) VALUES('alpha','shadow','running',?,?)",(clock.isoformat(),clock.isoformat()))
    for query in ('','?cols=2&rows=2','?cols=0&rows=99','?rows=bad&cols=','?cols=4&cols=8&rows=1','?cols=%33&rows=2','?cols=-1&rows=1','?rows=+4'):
        compare(query)
    for status,days in [('completed',0),('failed',0),('revert_partial',0),('completed',3)]:
        with c:
            c.execute('UPDATE sleep_runs SET status=?,completed_at=?',(status,(clock-timedelta(days=days)).isoformat()))
        compare('?cols=5&rows=1')
    # Exercise the real pinned Python handler behind both Rust proxies. Blood
    # answers from the same local copy, with no cookie or credential forwarding.
    reserved.close()
    env=dict(PATH='',HOME=str(home),HERMES_HOME=str(home),CORTEX_HOME=str(home),CORTEX_DB=str(db),
             CORTEX_SRC=os.environ['CORTEX_SRC'],CORTEX_DASHBOARD_AUTH_FILE=str(auth_path),
             CORTEX_LIVE_DISCOVERY='0',CORTEX_MODEL_DIR=str(home/'none'),CORTEX_SEMANTIC_WEIGHT='0',
             CORTEX_PRELOAD='0',TMPDIR=str(home))
    script="from python_arm import _cortex_modules;_cortex_modules();from _cortex_bench_src.dashboard import serve_dashboard;import sys;serve_dashboard(sys.argv[1],port=int(sys.argv[2]),open_browser=False)"
    proxy=subprocess.Popen([sys.executable,'-B','-c',script,db,str(upstream)],env=env,cwd=ROOT,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    stack.callback(stop,proxy)
    deadline=time.monotonic()+12
    while True:
        assert proxy.poll() is None,'pinned dashboard failed to start'
        try:
            with socket.create_connection(('127.0.0.1',upstream),timeout=1):break
        except ConnectionRefusedError:
            if time.monotonic()>deadline:raise
            time.sleep(.05)
    before=c.serialize()
    for identity,expected in [(mid,200),('absent',404)]:
        replies=[]
        for port,name in [(upstream,'python'),*ports]:
            conn=http.client.HTTPConnection('127.0.0.1',port,timeout=5)
            try:
                headers={'Authorization':'Bearer '+bearer} if name=='blood' else {'Cookie':'cortex_session='+session}
                conn.request('GET','/api/memory?id='+identity,headers=headers)
                res=conn.getresponse()
                body=res.read()
                assert res.status==expected,(name,res.status)
                assert session.encode() not in body and bearer.encode() not in body
                replies.append(json.loads(body))
            finally:conn.close()
        assert all(item==replies[0] for item in replies)
    assert before==c.serialize()
    print('Authenticated memory and missing record matched Python directly, both Rust proxies and local Blood')
    print(count,'complete pulse responses matched standalone Rust, combined Rust and Blood; unauthenticated denied')
