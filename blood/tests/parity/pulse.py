"""Authenticated read-only pulse against one disposable loopback viewer store."""
import http.client, os, secrets, socket, subprocess
from datetime import datetime, timedelta, timezone
from reader import ROOT, Path, isolate, tempfile, json, add


def iso(moment):
    return moment.strftime('%Y-%m-%dT%H:%M:%S+00:00')


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    db = Path(tmp) / 'pulse.db'
    store = Store(db)
    db.chmod(0o600)
    c = store._conn
    binary = ROOT / 'cortex-bin'
    token = secrets.token_hex(32)
    env = {'PATH': '', 'HOME': tmp, 'CORTEX_VIEW_TOKEN': token}
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    url = 'http://127.0.0.1:' + str(port)
    server = subprocess.Popen([binary, '--db', db, 'dashboard', '--port', str(port), '--no-open'],
                              env=env, text=True, stdout=-1)
    try:
        assert server.stdout.readline().strip() == url + '/'

        def request(route, code, auth=True, bearer=None):
            headers = {}
            if auth:
                headers['Authorization'] = 'Bearer ' + (token if bearer is None else bearer)
            con = http.client.HTTPConnection('127.0.0.1', port, timeout=6)
            con.request('GET', route, None, headers)
            res = con.getresponse()
            text = res.read().decode()
            assert res.status == code, (route, res.status, code, text[:200])
            assert res.getheader('Cache-Control') == 'no-store'
            assert "frame-ancestors 'none'" in res.getheader('Content-Security-Policy')
            assert token not in text
            if code == 200:
                assert res.getheader('Content-Type') == 'application/json; charset=utf-8'
                return json.loads(text)
            assert 'lantern' not in text
            return None

        def pulse(route, code=200):
            before = c.execute('pragma data_version').fetchone()[0]
            result = request(route, code)
            assert c.execute('pragma data_version').fetchone()[0] == before, route
            return result

        request('/api/pulse', 401, auth=False)
        request('/api/pulse?cols=2&rows=2', 401, auth=False)
        request('/api/pulse', 401, bearer='wrong')
        request('/health', 401, auth=False)
        def check_health():
            oracle=Store(db)
            try:
                expected=dict(schema_version=1,store_schema=int(oracle._conn.execute(
                    "select value from meta where key='schema_version'").fetchone()[0]),
                    revision_scope='fresh_connection',retrieval_revision=list(oracle.retrieval_revision()),
                    memories=oracle._conn.execute('select count(*) from memories').fetchone()[0])
                actual=pulse('/health')
                assert actual==expected,(actual,expected)
                return actual
            finally:
                oracle.close()
        assert check_health()['memories']==0
        request('/api/pulse/extra', 404)
        request('/api/pulseX', 404)

        empty = {
            'schema_version': 1,
            'buckets': [0] * 240,
            'status': {
                'memories': {'active': 0, 'cold': 0, 'archived': 0, 'other': 0},
                'recalled_7d': None,
                'last_dream': {'state': 'not run yet', 'at': None, 'mode': None, 'run_id': None},
            },
            'note': 'the store is empty',
        }
        def headless(code=0):
            out=subprocess.run([binary,'--db',db,'pulse','--json'],capture_output=True,env=env,timeout=5)
            assert out.returncode==code and not out.stderr
            result=json.loads(out.stdout)
            if code:
                assert result['status'] is None and result['buckets'] is None and result['note'].startswith('unreadable:')
            return result
        assert pulse('/api/pulse') == headless() == empty
        assert pulse('/api/pulse?cols=abc&rows=') == empty

        def cells(route, expected):
            body = pulse(route)
            assert len(body['buckets']) == expected, (route, len(body['buckets']), expected)
            assert all(level in (0, 1, 2, 3, 4) for level in body['buckets'])
            return body

        cells('/api/pulse?cols=0&rows=100', 80)
        cells('/api/pulse?cols=81&rows=81', 6400)
        cells('/api/pulse?cols=-5&rows=2', 2)
        cells('/api/pulse?cols=2&rows=3', 6)
        cells('/api/pulse?cols=2&rows=3&cols=9&rows=9', 6)
        cells('/api/pulse?cols=%2B2&rows=+3', 6)
        cells('/api/pulse?cols=%203%20&rows=%32', 6)
        cells('/api/pulse?cols=999999999999999999999999&rows=1', 40)
        cells('/api/pulse?cols=1.5&rows=1', 40)
        cells('/api/pulse?rows=0', 40)

        a = add(store, 'A violet lantern by the door.')
        b = add(store, 'The wick is in a glass jar.')
        d = add(store, 'A brass handle <b>not markup</b>.')
        q = add(store, 'A synthetic quarantined record.')
        c.execute("update memories set state='cold' where id=?", (b,))
        c.execute("update memories set state='archived' where id=?", (d,))
        c.execute("update memories set state='quarantined' where id=?", (q,))
        c.commit()
        # Full-store counts are local operator data until the whole store is visible.
        pulse('/api/pulse', 403)
        pulse('/health', 403)
        body = headless()
        assert body['status']['memories'] == {'active': 1, 'cold': 1, 'archived': 1, 'other': 1}
        assert body['note'] is None
        with c:
            c.execute("UPDATE memories SET approval_state='operator_approved', state=CASE WHEN id=? THEN 'cold' ELSE 'active' END", (b,))
        assert check_health()['memories']==4
        assert headless()==pulse('/api/pulse')
        assert body['buckets'] == [0] * 240

        now = datetime.now(timezone.utc)
        c.execute("insert into access_log(memory_id,event,created_at) values(?,?,?)",
                  (a, 'noted', iso(now)))
        c.execute("insert into access_log(memory_id,event,created_at) values(?,?,?)",
                  (a, 'retrieved', '2001-01-01T00:00:00+00:00'))
        c.commit()
        assert pulse('/api/pulse')['status']['recalled_7d'] is None
        c.execute("insert into access_log(memory_id,event,created_at) values(?,?,?)",
                  (a, 'retrieved', iso(now)))
        c.execute("insert into access_log(memory_id,event,created_at) values(?,?,?)",
                  (a, 'selected', iso(now)))
        c.execute("insert into access_log(memory_id,event,created_at) values(?,?,?)",
                  (b, 'injected', iso(now)))
        c.execute("insert into access_log(memory_id,event,created_at) values(?,?,?)",
                  (b, 'used', iso(now)))
        c.commit()
        assert pulse('/api/pulse')['status']['recalled_7d'] == 2

        usage = [
            ('t1', '2020-01-01T00:00:00+00:00', 0),
            ('t2', '2020-01-02T00:00:00+00:00', 1),
            ('t2', '2020-01-02T00:00:01+00:00', 0),
            ('t2', '2020-01-02T00:00:02+00:00', 0),
            ('t2', '2020-01-02T00:00:03+00:00', 0),
            ('t3', '2020-01-03T00:00:00+00:00', 1),
            ('t3', '2020-01-03T00:00:01+00:00', 0),
            ('t4', '2020-01-04T00:00:00+00:00', 1),
            ('t4', '2020-01-04T00:00:01+00:00', 1),
            ('t4', '2020-01-04T00:00:02+00:00', 1),
            ('t4', '2020-01-04T00:00:03+00:00', 0),
            ('t5', '2020-01-05T00:00:00+00:00', 1),
        ]
        for index, (task, at, used) in enumerate(usage):
            c.execute("insert into usage_records(usage_id,task_id,memory_id,created_at,used) "
                      "values(?,?,?,?,?)", (str(index), task, a, at, used))
        c.commit()
        assert pulse('/api/pulse?cols=5&rows=1')['buckets'] == [0, 1, 2, 3, 4]
        assert pulse('/api/pulse?cols=7&rows=1')['buckets'] == [0, 0, 0, 1, 2, 3, 4]
        assert pulse('/api/pulse?cols=3&rows=1')['buckets'] == [2, 3, 4]
        assert pulse('/api/pulse')['buckets'][-5:] == [0, 1, 2, 3, 4]
        assert pulse('/api/pulse?cols=2&rows=2')['buckets'] == [1, 2, 3, 4]

        started = '2026-11-27T15:04:00+00:00'
        c.execute("insert into sleep_runs(run_id,mode,status,cutoff_at,started_at) "
                  "values('run-1','shadow','running',?,?)", (started, started))
        c.commit()
        assert pulse('/api/pulse')['status']['last_dream'] == {
            'state': 'running', 'at': started, 'mode': 'shadow', 'run_id': 'run-1'}

        recent = iso(now - timedelta(hours=1))
        old = iso(now - timedelta(hours=40))
        c.execute("update sleep_runs set status='completed',completed_at=? where run_id='run-1'", (recent,))
        c.commit()
        dream = pulse('/api/pulse')['status']['last_dream']
        assert dream == {'state': 'fresh', 'at': recent, 'mode': 'shadow', 'run_id': 'run-1'}
        c.execute("update sleep_runs set completed_at=? where run_id='run-1'", (old,))
        c.commit()
        assert pulse('/api/pulse')['status']['last_dream']['state'] == 'stale'
        c.execute("update sleep_runs set status='failed',completed_at=? where run_id='run-1'", (recent,))
        c.commit()
        assert pulse('/api/pulse')['status']['last_dream']['state'] == 'failed'
        c.execute("update sleep_runs set completed_at=? where run_id='run-1'", (old,))
        c.commit()
        assert pulse('/api/pulse')['status']['last_dream']['state'] == 'stale'
        c.execute("update sleep_runs set status='reverted',completed_at=? where run_id='run-1'", (recent,))
        c.commit()
        assert pulse('/api/pulse')['status']['last_dream']['state'] == 'fresh'
        newer = '2026-11-27T16:00:00+00:00'
        c.execute("insert into sleep_runs(run_id,mode,status,cutoff_at,started_at) "
                  "values('run-2','apply','running',?,?)", (newer, newer))
        c.commit()
        assert pulse('/api/pulse')['status']['last_dream'] == {
            'state': 'running', 'at': newer, 'mode': 'apply', 'run_id': 'run-2'}

        store.close()
        for suffix in ('', '-wal', '-shm'):
            sidecar = Path(str(db) + suffix)
            if sidecar.exists():
                sidecar.unlink()
        db.write_bytes(b'invalid sqlite fixture' * 400)
        db.chmod(0o600)
        request('/api/pulse', 503)
        request('/health', 503)
        headless(3)
        db.unlink()
        headless(3)
        request('/health', 503)
        request('/api/pulse', 503)
        assert not db.exists()
        print('pulse empty/populated, buckets, dimensions, recall, dream states and auth passed')
    finally:
        server.terminate()
        server.wait(timeout=5)
