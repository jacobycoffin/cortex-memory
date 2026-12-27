"""Test the binary without any interpreter available on its PATH."""
import subprocess, tempfile, os
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

with tempfile.TemporaryDirectory() as d:
    log = Path(d)/'db'
    def run(*args, ok=True):
        p = subprocess.run(['./cortex-bin', log, *args], capture_output=True,
                           env={'PATH':d}, timeout=5)
        assert (p.returncode == 0) == ok, (p, args)
        return p.stdout
    def add(i):
        assert run('remember','demo',str(i),'token '+str(i)) == b'OK\n'
    add(0)
    with ThreadPoolExecutor(8) as pool:
        list(pool.map(add, range(1,65)))
    raw = log.read_bytes()
    assert len(raw.splitlines()) == 66
    for i in range(65):
        assert run('history','demo',str(i)) == f'REV\ttrue\ttoken {i}\n'.encode()
    def reject():
        run('remember','demo','bad','bad',ok=False)
    for suffix in (b'partial',b'\n',b'active\tdemo\t-\t-\n',b'remember\tdemo\tx\t\xff\n'):
        log.write_bytes(raw+suffix)
        reject()
        assert log.read_bytes() == raw+suffix
    log.write_bytes(raw)
    log.chmod(0o644); reject(); log.chmod(0o600)
    other = Path(d)/'other'
    os.link(log,other); reject(); log.unlink()
    log.symlink_to(other); reject(); log.unlink()
    os.mkfifo(log); reject()
    assert other.read_bytes() == raw
    print('Native CLI: concurrent append, replay, malformed events, permissions, links and FIFO PASS')
