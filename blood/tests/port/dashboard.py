"""No GUI, browser, live profile or service manager. Only an ephemeral loopback listener."""
from contextlib import closing, contextmanager
import http.client
import json
from pathlib import Path
import secrets
import select
import socket
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'parity'))
from reader import ROOT, add, isolate


@contextmanager
def dashboard(token):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    command = [ROOT/'cortex-bin','--db',db,'dashboard','--port',str(port),'--no-open']
    env = dict(HOME=home, PATH='', CORTEX_VIEW_TOKEN=token)
    server = subprocess.Popen(command, env=env, cwd=home, stdout=subprocess.PIPE, text=True)
    try:
        assert select.select([server.stdout],[],[],6)[0]
        assert server.stdout.readline().strip() == f'http://127.0.0.1:{port}/'
        def get(route, key=token, status=200):
            with closing(http.client.HTTPConnection('127.0.0.1',port,timeout=5)) as conn:
                conn.request('GET',route,headers={'Authorization':'Bearer '+key})
                res = conn.getresponse()
                body = res.read().decode()
                assert res.status == status and res.getheader('Cache-Control') == 'no-store'
                assert token not in body
                if status != 200:
                    assert 'lantern' not in body and a not in body
                    return
                return json.loads(body) if route.startswith('/api/') else body
        yield get
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'brain.db'
    with closing(isolate(home)(db)) as store:
        db.chmod(0o600)
        a = add(store,'The workshop uses an amber lantern.')
        b = add(store,'The wick is made of linen.')
        assert store.add_edge(a,b,'related',evidence_type='manual',explanation='fixture')
        with store._conn:
            store._conn.execute("UPDATE memories SET approval_state='operator_approved' WHERE id IN (?,?)", (a,b))
        explanation = store.explain(a)
        before = store._conn.serialize()
        version = store._conn.execute('pragma data_version').fetchone()
        old = secrets.token_hex(32)
        for key in (old,secrets.token_hex(32)):
            with dashboard(key) as get:
                if key != old:
                    get('/api/snapshot',old,401)
                    get('/api/memory?id='+a,old,401)
                assert 'id=search' in get('/')
                assert 'onsubmit' in get('/viewer.js')
                graph = get('/api/snapshot')
                assert not graph['review_writes_enabled']
                hits = [r['id'] for r in graph['memories'] if 'lantern' in r['content']]
                assert hits == [a]
                edge, = graph['edges']
                assert {edge['src_id'],edge['dst_id']} == {a,b}
                assert get('/api/memory?id='+a) == explanation
                # Activity aggregates are not a record of a retrieval decision.
                assert get('/api/pulse')['status']['recalled_7d'] in (None,0)
                assert not graph.get('trace')
                command = [ROOT/'cortex-bin','--db',db,'recall','lantern','--json']
                for traced in (False,True):
                    env = dict(PATH='',HOME=home)
                    if traced:
                        env['CORTEX_BLOOD_TRACE'] = 'stderr'
                    p = subprocess.run(command,env=env,capture_output=True,text=True,check=True,timeout=6)
                    assert [m['id'] for m in json.loads(p.stdout)['memories']] == hits
                    if traced:
                        trace = json.loads(p.stderr)
                        assert trace['surface'] == 'lexical'
                        assert [x['decision'] for x in trace['candidates']] == ['selected']
                        assert a not in p.stderr and 'lantern' not in p.stderr
                    else:
                        assert p.stderr == ''
            assert store._conn.execute('pragma data_version').fetchone() == version
            assert store._conn.serialize() == before
