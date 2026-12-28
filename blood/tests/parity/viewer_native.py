"""Compile the same Swift transport as the app and exercise it on loopback."""
import secrets
import socket
from reader import ROOT, Path, isolate, tempfile, subprocess

with tempfile.TemporaryDirectory() as home:
    Store=isolate(home)
    db=Path(home).resolve()/'local.db'
    Store(db).close()
    db.chmod(0o600)
    native=ROOT/'clients/macos'
    smoke=Path(home)/'smoke'
    subprocess.run(['xcrun','swiftc','-parse-as-library',native/'Operator.swift',native/'Smoke.swift','-o',smoke],check=True)
    token=secrets.token_hex(32)
    env={'PATH':'','HOME':home,'CORTEX_VIEW_TOKEN':token}
    binary=ROOT/'cortex-bin'
    subprocess.run([binary,'--write-db',db,'remember','synthetic-dial','The observatory uses a red dial.'],
                   env=env,check=True,capture_output=True)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port=sock.getsockname()[1]
    server=subprocess.Popen([binary,'--db',db,'dashboard','--allow-review','--port',str(port)],
                            stdout=-1,text=True,env=env)
    try:
        assert server.stdout.readline().strip()==f'http://127.0.0.1:{port}/'
        result=subprocess.run([smoke],input=f'{port}\n{token}\n',text=True,env={'HOME':home,'PATH':''},
                              timeout=20,check=True,capture_output=True)
        assert result.stdout.strip()=='PASS native client setup validation, authentication, service health, status, correction, explanation, pause and resume', result.stdout
        assert token not in result.stdout+result.stderr
    finally:
        server.terminate()
        server.wait(timeout=5)
