"""P-SEC-01: SQLite writes and rollback on a pinned Python-created store."""
from reader import isolate, read, tempfile, Path, add
from refusal import invoke, safe, values, samples
from importlib import import_module
import hashlib


def snapshot(c):
    return {name:[tuple(row) for row in c.execute(f'SELECT * FROM "{name}"')]
            for name, in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name!='secret_refusals'")}


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    db = Path(tmp)/'write.db'
    store = Store(db)
    db.chmod(0o600)
    c = store._conn
    policy = import_module('_cortex_bench_src.secret_refusal')
    original = add(store,'The synthetic kite is purple.')
    assert invoke('--write-db',db,'remember','prior',safe) == 'OK\n'
    assert read(db,'fts','vault')[0]['id'] == 'prior'
    assert c.execute("SELECT content_hash FROM memories WHERE id='prior'").fetchone()[0] == hashlib.sha256(safe.lower().encode()).hexdigest()
    assert [x[0] for x in c.execute('pragma integrity_check')] == ['ok']
    before = snapshot(c)
    cases = [(op,uid,v) for v in values for op,uid in [('remember','NeverEchoMemory'),('correct','prior'),('correct',original)]]
    cases.append(('remember',samples[0],safe))
    for i,(op,uid,text) in enumerate(cases):
        assert invoke('--write-db',db,op,uid,text,code=1) == 'REFUSED\n',i
    assert before == snapshot(c)
    assert policy.refusal_count(store) == len(cases)
    assert tuple(c.execute('SELECT id,count,reasons_json FROM secret_refusals').fetchone()) == (1,len(cases),'["credential"]')
    # Closing a raw descriptor in the Python writer process drops POSIX SQLite locks.
    import subprocess, sys
    data = subprocess.check_output([sys.executable, '-B', '-c',
        "import pathlib,sys; sys.stdout.buffer.write(b''.join(pathlib.Path(p).read_bytes() for p in sys.argv[1:]))",
        *db.parent.glob('write.db*')])
    for s in [*values,'NeverEchoMemory','DiscardThisProse']:
        key = hashlib.sha256(s.lower().encode())
        assert all(b not in data for b in [s.encode(),key.digest(),key.hexdigest().encode()])
    assert invoke('--write-db',db,'correct',original,'new text',code=1) == ''
    c.execute("CREATE TRIGGER fail_version BEFORE INSERT ON memory_versions BEGIN SELECT RAISE(ABORT,'stop'); END")
    c.commit()
    import sqlite3
    with sqlite3.connect(db) as probe:
        assert probe.execute("SELECT count(*) FROM sqlite_master WHERE name='fail_version'").fetchone()[0] == 1
    assert invoke('--write-db',db,'correct','prior','rollback',code=1) == ''
    assert before == snapshot(c)
    c.execute('DROP TRIGGER fail_version')
    c.commit()
    changed = "The inventor's   umbrella is copper."
    assert invoke('--write-db',db,'correct','prior',changed) == 'OK\n'
    assert not read(db,'fts','vault') and read(db,'fts','umbrella')[0]['id']=='prior'
    versions = store.versions('prior')
    assert len(versions)==2 and sum(v['system_to'] is None for v in versions)==1
    assert not list(c.execute('pragma foreign_key_check'))
    # SQLite 3.53.1 caches FTS metadata across external commits until MATCH.
    with sqlite3.connect(db) as fresh:
        assert fresh.execute('pragma integrity_check').fetchall() == [('ok',)]
    assert not list(c.execute("SELECT rowid FROM memory_fts WHERE memory_fts MATCH 'vault'"))
    assert [x[0] for x in c.execute("SELECT memory_id FROM memory_fts WHERE memory_fts MATCH 'umbrella'")] == ['prior']
    errors = [row[0] for row in c.execute('pragma integrity_check')]
    assert errors == ['ok'], errors[:5]
    store.close()
    print('SQLite refusals:',len(cases),'snapshot, raw files, rollback, Python versions and FTS PASS')
