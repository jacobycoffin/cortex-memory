"""P-STO-04: restore committed WAL rows, but not later edits."""
from pathlib import Path
import sqlite3
import subprocess
import tempfile
from schema import ROOT, isolate


def project(conn):
    tables = [r[0] for r in conn.execute("SELECT name FROM pragma_table_list WHERE type='table' AND schema='main' AND name NOT LIKE 'sqlite_%'")]
    rows = {t:sorted(map(tuple,conn.execute(f'SELECT * FROM "{t}"')),key=repr) for t in tables}
    for key in ('memories','memory_versions','edges','edge_evidence','memory_recall_set_events'):
        assert rows[key], key
    rows['hits'] = [tuple(r) for r in conn.execute("SELECT memory_id,content FROM memory_fts WHERE memory_fts MATCH 'violet' ORDER BY memory_id")]
    assert len(rows['hits']) == 1
    return rows


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    db, snap, restored = (Path(tmp)/f'{name}.db' for name in ('source','snapshot','restored'))
    binary = ROOT/'cortex-bin'
    subprocess.check_call([binary,'--init-db',db])
    store = Store(db)
    try:
        conn = store._conn
        conn.execute('PRAGMA wal_autocheckpoint=0')
        conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        def add(text):
            uid,created = store.add_memory(text, source_type='benchmark', source_category='TOOL_VERIFIED',storage_policy='explicit')
            assert created
            return uid
        a = add('The copper lantern is in the west shed.')
        b = add('The spare wick is stored beside the gate.')
        assert store.correct_memory(a,'The violet lantern is in the east shed.',reason='fixture correction')
        assert store.add_edge(a,b,'related',evidence_type='manual',explanation='Equipment kit')
        original = project(conn)
        assert Path(str(db)+'-wal').stat().st_size > 0
        subprocess.check_call([binary,'--backup-db',db,snap])
        assert snap.stat().st_mode & 0o777 == 0o600
        add('The latest bicycle delivery is on Friday.')
        assert project(conn) != original
        assert subprocess.run([binary,'--backup-db',db,snap]).returncode == 1
    finally:
        store.close()
    subprocess.check_call([binary,'--restore-db',snap,restored])
    for path in (snap,restored):
        with sqlite3.connect(path) as conn:
            assert project(conn) == original
            assert conn.execute('pragma integrity_check').fetchall() == [('ok',)]
            assert not conn.execute('pragma foreign_key_check').fetchall()
    bad = Path(tmp)/'bad.db'
    bad.write_bytes(b'not sqlite')
    bad.chmod(0o600)
    target = Path(tmp)/'refused.db'
    assert subprocess.run([binary,'--restore-db',bad,target]).returncode == 1
    assert not target.exists()
    print('WAL snapshot/restore, FTS, versions, edge evidence, audit, later-write isolation and refusal passed')
