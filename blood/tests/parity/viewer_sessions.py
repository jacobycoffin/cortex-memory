"""Private disposable v34 fixture. No ambient auth, network clients or live profiles."""
import http.client
import socket
import time
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    from _cortex_bench_src.dashboard_auth import DashboardAuth
    db = Path(home).resolve()/'local.db'
    store = Store(db)
    db.chmod(0o600)
    binary = ROOT/'cortex-bin'
    env = {'PATH':'','HOME':home}
    auth = DashboardAuth(db.parent/'dashboard-auth.json')
    initial = auth.reset(username='viewer')
    login = dict(username='viewer', password=initial)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    origin = f'http://127.0.0.1:{port}'
    server = subprocess.Popen([binary,'--db',db,'dashboard','--port',str(port),'--allow-review'],
                              stdout=-1,text=True,env=env)
    cookie = ''
    def call(route, data=None, status=200, csrf='1', site=origin):
        global cookie
        client = http.client.HTTPConnection('127.0.0.1',port,timeout=6)
        headers={'Cookie':cookie}
        if data is not None:
            headers.update({'Content-Type':'application/json','Origin':site,'X-Cortex-Request':csrf})
        client.request('GET' if data is None else 'POST','/api/'+route,
                       None if data is None else json.dumps(data),headers)
        response = client.getresponse()
        raw = response.read()
        assert response.status==status,(route,response.status,status)
        assert response.getheader('Cache-Control')=='no-store'
        changed=response.getheader('Set-Cookie')
        if changed:
            assert 'HttpOnly' in changed and 'SameSite=Strict' in changed
            cookie=changed.split(';')[0]
        if status==200:
            return json.loads(raw)
        assert initial.encode() not in raw
    def write(op,key,text):
        subprocess.run([binary,'--write-db',db,op,key,text],check=True,capture_output=True,env=env)
    try:
        assert server.stdout.readline().strip()==origin+'/'
        assert not call('auth/status')['authenticated']
        call('snapshot',status=401)
        call('auth/login',login,403,csrf='')
        call('auth/login',login,403,site='http://example.invalid')
        call('auth/login',dict(login,password='bad'),401)
        assert call('auth/login',login)['must_change_password']
        assert auth.session_from_cookie(cookie)
        call('snapshot',status=403)
        call('auth/change-password',dict(current_password=initial,new_password='short'),400)
        old=cookie
        fresh='long synthetic phrase 125'
        assert call('auth/change-password',dict(current_password=initial,new_password=fresh))['success']
        assert auth.verify_password('viewer',fresh) and auth.session_from_cookie(cookie)
        assert not auth.session_from_cookie(old)
        valid=cookie
        for cookie in [old,valid+'x','cortex_session='+auth.issue_session(now=int(time.time())-43201)]:
            call('snapshot',status=401)
        cookie='cortex_session='+auth.issue_session()
        assert call('auth/status')['username']=='viewer'
        assert not call('snapshot')['provider_recall_paused']
        store.add_memory("The cedar workshop uses a violet lantern.",source_type="benchmark",source_category="TOOL_VERIFIED",storage_policy="explicit",approval_state="operator_approved")
        pause=dict(paused=True,confirm=True)
        call('provider/pause',pause,403,csrf='')
        call('provider/pause',dict(pause,confirm=False),403)
        call('provider/pause',pause)
        assert call('snapshot')['provider_recall_paused']
        def recall():
            return json.loads(subprocess.check_output([binary,'--provider','cortex',db,'What color is the cedar workshop lantern?'],env=env))
        assert recall()['paused']
        call('provider/pause',dict(pause,paused=False))
        assert not recall().get('paused')
        before='The observatory uses a bronze dial.'
        after='The observatory uses a brass dial.'
        write('remember','dial',before)
        correction=dict(id='dial',previous=before,replacement=after,confirm=True)
        call('memory/correct',dict(correction,previous='old'),409)
        call('memory/correct',correction)
        call('memory/correct',correction,409)
        detail=call('memory?id=dial')
        assert detail['memory']['content']==after and len(detail['versions'])==2
        from _cortex_bench_src import audit_view
        assert call('why?id=dial')==audit_view.why_memory(store,'dial')
        with store._conn:
            for index,selected in enumerate([True,False]):
                key=f'trace-{index}'
                pool=json.dumps([{'memory_id':'dial','selected':selected,'reason':'budget'}])
                store._conn.execute("""INSERT INTO memory_traces(trace_id,task_id,goal,context_summary,
                    task_type,recall_mode,retrieval_reason,candidate_memories_json,selected_memory_ids_json,
                    created_at,updated_at) VALUES (?,?,'synthetic','fixture','general','search','fixture',?,?,
                    datetime('now'),datetime('now'))""",(key,key,pool,json.dumps(['dial'] if selected else [])))
        assert call('why?id=dial')==audit_view.why_memory(store,'dial')
        assert call('snapshot')['traces'][0]['selected']==[]
        call('why?id=missing',status=404)
        call('capture/pause',pause)
        state=call('snapshot')
        assert state['proposal_capture_paused'] and not state['provider_recall_paused']
        refused=subprocess.run([binary,'--write-db',db,'stage','silver','The instrument uses a silver reflector.'],
                               capture_output=True,env=env)
        assert refused.returncode and not call('snapshot')['pending']
        call('capture/pause',dict(pause,paused=False))
        write('stage','silver','The instrument uses a silver reflector.')
        batch=dict(proposal_ids=['silver'],preview='',confirm=False)
        route='review/creation/batch'
        proof=call(route,batch)[0]['confirmation']
        call(route,dict(batch,confirm=True,preview='a'*64),409)
        mid=call(route,dict(batch,confirm=True,preview=proof))[0]['memory_id']
        undo=dict(review_id=call('snapshot')['reversible'][0]['review_id'],confirm=True)
        call('review/undo',dict(undo,confirm=False),403)
        call('review/undo',undo)
        assert store.get_memory(mid)['state']=='archived'
        # Archiving makes this store a partial view. Even an authenticated
        # replay is denied before any details about the old review are shared.
        call('review/undo',undo,403)
        assert not call('snapshot')['review_writes_enabled']
        assert store.get_memory(mid)['state']=='archived'
        assert call('auth/logout',{})['success'] and cookie=='cortex_session='
        call('snapshot',status=401)
        cookie=valid
        auth.reset(username='viewer')
        call('snapshot',status=401)
        for _ in range(8):
            call('auth/login',login,401)
        call('auth/login',login,429)
        auth.path.unlink()
        call('snapshot',status=503)
        print('PASS cookie interoperability, rotation, CSRF, throttle, provider pause, correction history, audited batch and undo')
    finally:
        server.terminate()
        server.wait(timeout=5)
        store.close()
