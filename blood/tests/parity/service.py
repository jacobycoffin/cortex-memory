"""Offline differential checks. Only synthetic profiles and IPv4 loopback."""
import base64
from contextlib import contextmanager
from http.client import HTTPConnection
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
import pty
import sqlite3
import secrets
import signal
import socket
import threading
import time

from lifecycle import fixture, module, subprocess, json
from reader import ROOT, add

BLOOD = [ROOT / 'cortex-bin', '--rust-service']
RUST = ROOT / '.blood/rust-target/debug'
RS = [RUST / 'cortex-rs']


def run(cmd, *args, code=0, **env):
    p = subprocess.run([*cmd, *args], env={**local, **env}, capture_output=True, timeout=10)
    assert p.returncode == code, (args, p.returncode, p.stderr, p.stdout[:200])
    return p.stdout, p.stderr


def compare(*args, code=0, structured=False):
    a, b = [run(cmd, *args, code=code) for cmd in (RS, BLOOD)]
    if structured:
        assert json.loads(a[0]) == json.loads(b[0]) and a[1] == b[1], (args, a, b)
    else:
        assert a == b, (args, a, b)


def request(port, path, method='GET', headers=None, body=None):
    conn = HTTPConnection('127.0.0.1', port, timeout=9)
    try:
        conn.request(method, path, body=body, headers=headers or {})
        res = conn.getresponse()
        raw = res.read()
        if res.getheader('Content-Type', '').startswith('application/json'):
            raw = json.loads(raw)
        return res.status, raw, res.headers
    finally:
        conn.close()


@contextmanager
def daemon(cmd, **env):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    if 'CORTEX_VIEW_TOKEN' not in env:
        port = 0
    p = subprocess.Popen([*cmd, 'serve', '--bind', f'127.0.0.1:{port}', '--assets', assets],
                         cwd=home, env={**local, **env}, stderr=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        if port == 0:
            import select
            assert select.select([p.stderr], [], [], 5)[0]
            line = p.stderr.readline().decode()
            assert line.startswith('cortex-http listening on 127.0.0.1:'), line
            port = int(line.rsplit(':', 1)[1])
        for _ in range(150):
            if p.poll() is not None:
                raise AssertionError((cmd, p.returncode, p.stderr.read()))
            try:
                request(port, '/')
                break
            except ConnectionRefusedError:
                time.sleep(.03)
        else:
            raise AssertionError('daemon startup timeout')
        yield port
    finally:
        p.terminate()
        p.wait(timeout=9)
        assert p.returncode == 0, (cmd, p.returncode)


class Upstream(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == '/chunks':
            self.send_response(200)
            self.send_header('Transfer-Encoding', 'chunked')
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(b'2\r\nhi\r\n1\r\n!\r\n0\r\n\r\n')
            return
        if self.path == '/slow':
            time.sleep(6)
            return
        size = int(self.headers.get('Content-Length', '0'))
        payload = json.dumps([self.command, self.path, self.rfile.read(size).decode(),
                              [self.headers.get(h) for h in ('Host', 'Cookie', 'Authorization',
                               'X-Forwarded-For', 'X-Forwarded-Proto', 'X-Cortex-Request',
                               'Content-Type', 'X-Discard')]]).encode()
        self.send_response(202)
        self.send_header('Content-Type', 'application/json')
        self.send_header('X-Discard', 'private')
        self.send_header('Set-Cookie', 'a=1')
        self.send_header('Set-Cookie', 'b=2')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_POST = do_GET


with fixture() as (store, db, c):
    home = db.parent
    assets = home / 'assets'
    assets.mkdir()
    (assets / 'dashboard.html').write_bytes(b'<title>fixture</title>')
    (assets / 'dashboard.js').write_bytes(b'// synthetic')
    (assets / 'favicon.ico').write_bytes(bytes(range(256)))
    (assets / 'vendor').mkdir()
    (assets / 'vendor/lib.js').write_bytes(b'// asset')
    fresh = home / 'fresh.db'
    local = dict(HOME=str(home), HERMES_HOME=str(home), PATH='', CORTEX_DB=str(fresh), NO_COLOR='1')
    compare('--help')
    for args in [('status',), ('status', '--json', 'x'), ('recall', '--limit', '0'),
                 ('remember', '--json', '--kind'), ('pulse', '--cols', '0'), ('oops',)]:
        compare(*args, code=2)
    for name in ('status', 'sleep-status'):
        compare(name, '--json', code=3, structured=True)
    compare('pulse', '--once', code=3)
    assert not fresh.exists()
    run(BLOOD[:1], '--init-db', fresh)
    phrase = 'The harbor project uses an amber lantern for navigation.'
    compare('remember', phrase, '--json', code=3, structured=True)
    saved = json.loads(run(BLOOD, 'remember', phrase, '--kind', 'decision', '--json',
                           CORTEX_BLOOD_WRITES='yes')[0])
    assert saved['memory_id'] and not saved['proposal']
    for name in ('status', 'sleep-status'):
        compare(name, '--json', structured=True)
    compare('recall', 'lantern', '--json', structured=True)
    compare('recall', 'absent', '--json', code=1, structured=True)
    assert json.loads(run(BLOOD, 'recall', 'lantern', '--json')[0])['memories'][0]['id'] == saved['memory_id']
    compare('pulse', '--once', '--interval=.1', '--ascii')
    compare('dream', '--follow')
    # The Rust test schema deliberately omits optional Sleep child tables.
    minimal = home / 'minimal.db'
    contract = (ROOT.parent / 'rust/crates/cortex-cli/tests/json_contract.rs').read_text()
    with sqlite3.connect(minimal) as conn:
        minimal.chmod(0o600)
        conn.executescript(contract.split('const REQUIRED_SQL: &str = "', 1)[1].split('";', 1)[0])
        conn.execute("INSERT INTO sleep_runs(run_id,mode,status,cutoff_at,started_at) VALUES('amber','shadow','completed','2026-01-01','2026-01-01T10:10:10Z')")
    conn.close()
    for name in ('status', 'sleep-status'):
        compare('--db', minimal, name, '--json', structured=True)
    compare('--db', minimal, 'dream', '--once')
    compare('--db', minimal, 'pulse', '--once')
    for name in ('pulse', 'dream'):
        frames = []
        for cmd in (RS, BLOOD):
            master, slave = pty.openpty()
            try:
                dims = ['--rows', '1', '--cols', '3'] if name == 'pulse' else []
                subprocess.run([*cmd, '--db', minimal, name, '--once', *dims], stdout=slave,
                               env={**local, 'NO_COLOR':''}, check=True, timeout=5)
                frames.append(os.read(master, 8192))
            finally:
                os.close(slave)
                os.close(master)
        assert frames[0] == frames[1] and b'\x1b[' in frames[1], name
    for cmd in (RS, BLOOD):
        p = subprocess.Popen([*cmd, 'pulse', '--rows', '1', '--interval', '.05'], env=local, stdout=subprocess.PIPE)
        try:
            import select
            assert select.select([p.stdout], [], [], 4)[0]
            time.sleep(.2)
            p.send_signal(signal.SIGINT)
            frames = p.communicate(timeout=4)[0]
            assert frames.count(b'cortex  ') >= 2 and p.returncode == 0, (cmd, frames)
        finally:
            if p.poll() is None:
                p.kill()
                p.wait()
    print('PASS headless, native init/write/restart, watch and signal stop', flush=True)

    # Operator approval is required before the viewer can publish this CLI record.
    with sqlite3.connect(fresh) as review:
        review.execute("UPDATE memories SET approval_state='operator_approved' WHERE id=?", (saved['memory_id'],))
    review.close()
    bearer = secrets.token_hex(32)
    for _ in range(2):
        with daemon(BLOOD, CORTEX_VIEW_TOKEN=bearer) as port:
            assert request(port, '/api/snapshot')[0] == 401
            headers = {'Authorization': 'Bearer ' + bearer}
            graph = request(port, '/api/snapshot', headers=headers)[1]
            assert graph['memories'][0]['id'] == saved['memory_id'] and not graph['review_writes_enabled']
            assert request(port, '/health', headers=headers)[1]['memories'] == 1
            assert request(port, '/api/pulse?cols=2&rows=1', headers=headers)[0] == 200
    print('PASS headless shared dashboard restart, graph, health and pulse', flush=True)
    local['CORTEX_DB'] = str(db)
    password = secrets.token_urlsafe(28)
    auth_path = home / 'auth.json'
    auth = module('dashboard_auth').DashboardAuth(auth_path)
    auth.ensure('viewer', password, must_change=False)
    cookie = {'Cookie': 'cortex_session=' + auth.issue_session()}
    basic = {'Authorization': 'Basic ' + base64.b64encode(('viewer:' + password).encode()).decode()}
    local.update(CORTEX_DASHBOARD_AUTH_FILE=str(auth_path), CORTEX_DASHBOARD_ALLOWED_HOSTS='localhost,127.0.0.1')
    verified = {'X-Cortex-Request': '1'}
    before = c.serialize()
    with ThreadingHTTPServer(('127.0.0.1', 0), Upstream) as upstream:
        threading.Thread(target=upstream.serve_forever, daemon=True).start()
        local['CORTEX_PYTHON_UPSTREAM'] = f'http://127.0.0.1:{upstream.server_port}'
        with daemon(RS) as rust, daemon(BLOOD) as blood:
            def pair(path, code, **kwargs):
                left, right = [request(p, path, **kwargs) for p in (rust, blood)]
                assert left[0] == right[0] == code and left[1] == right[1], (path, left[0], right[0], str(right[1])[:120])
                for h in ('Cache-Control', 'Content-Type', 'X-Frame-Options', 'Referrer-Policy',
                          'Content-Security-Policy', 'Permissions-Policy', 'ETag'):
                    assert left[2].get(h) == right[2].get(h), (path, h)
                return right[2]
            for path in ('/', '/dashboard.js', '/favicon.ico', '/vendor/l%69b.js'):
                pair(path, 200)
            pair('/vendor/../dashboard.js', 404)
            pair('/api/auth/status', 403, headers={'Host': 'foreign.invalid'})
            pair('/api/pulse', 401)
            pair('/api/pulse', 401, headers={'Cookie': 'cortex_session=' + auth.issue_session(now=1)})
            pair('/api/auth/status', 200, headers={'Cookie': cookie['Cookie'] + '.invalid'})

            for h in (cookie, basic):
                pair('/api/auth/status', 200, headers=h)
                pair('/api/pulse?cols=3&rows=2', 200, headers=h)
            pair('/api/auth/login', 403, method='POST')
            pair('/api/auth/login', 400, method='POST', headers=verified, body='[')
            response = pair('/api/auth/login', 200, method='POST', headers=verified,
                            body=json.dumps(dict(username='viewer', password=password)))
            token = response['Set-Cookie'].split(';')[0].split('=', 1)[1]
            assert auth.verify_session(token)
            pair('/api/auth/logout', 200, method='POST', headers={**verified, **cookie})
            proxy = pair('/api/snapshot?x=1', 202, method='POST', body='{"fixture":1}',
                         headers={'Host':'localhost', **verified, **cookie, **basic, 'X-Discard':'drop',
                                  'Content-Type':'application/json', 'X-Forwarded-Proto':'https',
                                  'X-Forwarded-For':'127.0.0.1'})
            assert not proxy.get('X-Discard') and proxy.get_all('Set-Cookie') == ['a=1', 'b=2']
            pair('/chunks', 200)
            start = time.monotonic()
            pair('/slow', 503)
            assert 9 <= time.monotonic() - start < 16
            upstream.shutdown()
            upstream.server_close()
            pair('/api/snapshot', 503)
            pair('/api/pulse', 200, headers=cookie)
            changed = request(blood, '/api/auth/change-password', 'POST', {**cookie, **verified},
                              json.dumps(dict(current_password=password, new_password=secrets.token_urlsafe(24))))
            assert changed[0] == 200 and auth.verify_session(changed[2]['Set-Cookie'].split(';')[0].split('=',1)[1])
            pair('/api/pulse', 401, headers=cookie)
            for i in range(9):
                pair('/api/auth/login', 429 if i == 8 else 401, method='POST', headers=verified, body='{}')
            pair('/api/auth/login', 429, method='POST', headers={**verified, 'X-Forwarded-For':'192.0.2.1'}, body='{}')
    for cmd in (RS, BLOOD):
        with daemon(cmd, CORTEX_DASHBOARD_TRUSTED_PROXIES='127.0.0.1') as port:
            def failed_login(client, **extra):
                headers = {**verified, 'X-Forwarded-For':client, **extra}
                return request(port, '/api/auth/login', method='POST', headers=headers, body='{}')[0]
            for _ in range(8):
                assert failed_login('192.0.2.1') == 401
            assert failed_login('192.0.2.1, 192.0.2.2') == 429
            assert failed_login('192.0.2.2') == 401
            assert failed_login('192.0.2.2', **{'CF-Connecting-IP':'192.0.2.1'}) == 429
    assert before == c.serialize()
    print('PASS assets, signed sessions, Basic, login/logout, rotation, throttle, proxy, timeout, recovery')

    # Native cookie-authenticated read-only snapshot and memory data without
    # an explicit Python upstream. Only synthetic records and disposable auth.
    first = add(store, 'The harbor chart marks a brass compass.')
    second = add(store, 'The archive stores a violet map.')
    assert store.add_edge(first, second, 'related', evidence_type='manual', explanation='fixture')
    with c:
        c.execute("UPDATE memories SET approval_state='operator_approved'")
    native_auth_path = home / 'native-auth.json'
    native_password = secrets.token_urlsafe(28)
    native_auth = module('dashboard_auth').DashboardAuth(native_auth_path)
    native_auth.ensure('viewer', native_password, must_change=False)
    native_cookie = {'Cookie': 'cortex_session=' + native_auth.issue_session()}
    native_basic = {'Authorization': 'Basic ' + base64.b64encode(('viewer:' + native_password).encode()).decode()}
    local.pop('CORTEX_PYTHON_UPSTREAM', None)
    native_env = {}
    native_env.update(CORTEX_DB=str(db), CORTEX_DASHBOARD_AUTH_FILE=str(native_auth_path),
                      CORTEX_DASHBOARD_ALLOWED_HOSTS='localhost,127.0.0.1')
    native_before = c.serialize()
    with daemon(BLOOD, **native_env) as port:
        assert request(port, '/api/snapshot')[0] == 401
        assert request(port, '/api/memory?id=' + first)[0] == 401
        assert request(port, '/api/snapshot', headers={'Cookie': 'cortex_session=invalid'})[0] == 401
        for headers in (native_cookie, native_basic):
            snap = request(port, '/api/snapshot', headers=headers)
            assert snap[0] == 200 and not snap[1]['review_writes_enabled']
            assert {row['id'] for row in snap[1]['memories']} == {first, second}
            assert len(snap[1]['edges']) == 1
            detail = request(port, '/api/memory?id=' + first, headers=headers)
            assert detail[0] == 200 and detail[1] == store.explain(first)
        assert request(port, '/api/memory?id=absent', headers=native_cookie)[0] == 404
        assert request(port, '/api/memory', headers=native_cookie)[0] == 404
        assert request(port, '/api/memory?id=' + first, 'POST', headers=native_cookie)[0] == 503
        assert c.serialize() == native_before
        with c:
            c.execute("UPDATE memories SET scope_json=? WHERE id=?", (json.dumps({'channel': 'amber'}), first))
        scoped_before = c.serialize()
        projected = request(port, '/api/snapshot', headers=native_cookie)
        assert projected[0] == 200
        assert {row['id'] for row in projected[1]['memories']} == {second}
        assert projected[1]['edges'] == [] and first not in json.dumps(projected[1])
        assert 'compass' not in json.dumps(projected[1])
        assert request(port, '/api/memory?id=' + first, headers=native_cookie)[0] == 403
        assert c.serialize() == scoped_before
        with c:
            c.execute("UPDATE memories SET scope_json='{}' WHERE id=?", (first,))
            c.execute("INSERT INTO meta(key,value) VALUES('blood_privacy_pause','1')")
        paused_before = c.serialize()
        paused = request(port, '/api/snapshot', headers=native_cookie)
        assert paused[0] == 200 and paused[1]['stats'] == {'memories': 0, 'edges': 0}
        assert request(port, '/api/memory?id=' + first, headers=native_cookie)[0] == 403
        assert c.serialize() == paused_before
        with c:
            c.execute("DELETE FROM meta WHERE key='blood_privacy_pause'")
        assert request(port, '/api/snapshot', headers=native_cookie)[1]['stats']['memories'] == 2
    missing = home / 'native-missing.db'
    assert not missing.exists()
    no_db_env = dict(native_env, CORTEX_DB=str(missing))
    with daemon(BLOOD, **no_db_env) as port:
        assert request(port, '/api/snapshot', headers=native_cookie)[0] == 503
        assert request(port, '/api/memory?id=' + first, headers=native_cookie)[0] == 503
        assert not missing.exists()
    print('PASS native cookie snapshot, memory detail, visibility, privacy and missing store')
