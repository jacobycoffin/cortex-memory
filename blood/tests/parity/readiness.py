"""Metadata only; the key file is synthetic padding, never real key material."""
import os, runpy
from lifecycle import fixture, json, subprocess, ROOT
from pathlib import Path

with fixture() as (store, db, c):
    oracle = runpy.run_path(str(Path(os.environ['CORTEX_SRC'])/'scripts/encryption_readiness.py'))
    key = db.with_suffix('.padding')
    other = db.with_suffix('.sample')
    other.write_bytes(b'not a database')
    other.chmod(0o600)
    def check(path):
        expected = oracle['report'](path, key)
        p = subprocess.run([ROOT/'cortex-bin','--encryption-readiness',path,key],
                           capture_output=True, env={'HOME':str(db.parent),'PATH':''})
        assert p.returncode == int(not expected['ready']) and not p.stderr
        assert json.loads(p.stdout) == {k:expected[k] for k in ('cipher_supported','database_state','key_ok','ready')}
    check(db)
    for size,mode in [(30,0o600),(32,0o644),(32,0o600)]:
        key.write_bytes(b'x'*size)
        key.chmod(mode)
        check(db)
        check(other)
    other.write_bytes(bytes(16))
    check(other)
    print('8 readiness projections matched; no path, key, or raw header in output')
