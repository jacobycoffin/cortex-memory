"""P-STO-02: registry apply, repeat, reverse and atomic failure on v34."""
import importlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import tempfile
from schema import ROOT, isolate, schema


def projection(conn):
    ddl = [(kind,name,' '.join(sql.split())) for kind,name,sql in schema(conn) if sql]
    rows = conn.execute('SELECT name,reversed_at IS NOT NULL FROM schema_migrations ORDER BY name').fetchall()
    assert [r[0] for r in conn.execute('PRAGMA integrity_check')] == ['ok']
    return ddl,list(map(tuple,rows))


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    migrations = importlib.import_module('_cortex_bench_src.migrations')
    names = [item.name for item in migrations.registry()]
    binary = ROOT/'cortex-bin'
    db = Path(tmp)/'native.db'
    subprocess.check_call([binary,'--init-db',db])
    store = Store(Path(tmp)/'reference.db')
    def change(op,name,ok=True,copy=True):
        cmd = [binary,'--migrate',db,op,name] + (['--assume-copy'] if copy else [])
        result = subprocess.run(cmd,env={'PATH':tmp},capture_output=True,timeout=10)
        assert result.returncode == (0 if ok else 1), (op,name,result)
    def status(*args, ok=True):
        result = subprocess.run([binary,'--migration-status',*map(str,args)],env={'PATH':tmp},
                                capture_output=True,text=True,timeout=10)
        assert result.returncode == (0 if ok else 1), (args,result.returncode,result.stdout,result.stderr)
        assert result.stderr == '', result.stderr
        return json.loads(result.stdout) if result.stdout else None
    try:
        with sqlite3.connect(db) as conn:
            initial = schema(conn)
            before = conn.serialize()
            report = status(db)
            assert report == dict(ok=True,applied=[],pending=names,reversed=[],problems=[]), report
            assert conn.serialize() == before
            assert conn.execute("select count(*) from sqlite_master where type='table' and name='schema_migrations'").fetchone()[0] == 0
            change('apply',names[0],False,False)
            change('reverse',names[0],False)
            change('apply',"not a migration",False)
            assert schema(conn) == initial
            for index,name in enumerate(names):
                assert migrations.apply(store,name,assume_copy=True)['applied']
                change('apply',name)
                assert projection(conn) == projection(store._conn), (name,set(projection(conn)[0]) ^ set(projection(store._conn)[0]))
                ledger = conn.execute('select * from schema_migrations').fetchall()
                change('apply',name)
                assert ledger == conn.execute('select * from schema_migrations').fetchall()
                report = status(db)
                assert report['ok'] and report['problems'] == []
                assert report['applied'] == names[:index+1]
                assert report['pending'] == names[index+1:]
                assert report['reversed'] == []
            reversed_seen = []
            for name in reversed(names):
                migrations.reverse(store,name)
                change('reverse',name)
                assert projection(conn) == projection(store._conn), (name,set(projection(conn)[0]) ^ set(projection(store._conn)[0]))
                change('reverse',name,False)
                reversed_seen.append(name)
                report = status(db)
                assert report['ok'] and report['problems'] == []
                assert report['applied'] == [n for n in names if n not in reversed_seen]
                assert report['pending'] == [n for n in names if n in reversed_seen]
                assert report['reversed'] == sorted(reversed_seen)
            conn.execute("CREATE TRIGGER refuse BEFORE INSERT ON schema_migrations BEGIN SELECT RAISE(ABORT, 'refused'); END")
            conn.commit()
            before = projection(conn)
            change('apply',names[1],False)
            assert projection(conn) == before
            conn.execute('DROP TRIGGER refuse')
            conn.commit()
            change('apply',names[1])
            assert migrations.apply(store,names[1],assume_copy=True)['applied']
            assert projection(conn) == projection(store._conn)
            report = status(db)
            assert report['ok'] and report['problems'] == []
            assert report['applied'] == [names[1]]
            assert report['reversed'] == [n for n in sorted(names) if n != names[1]]
            assert report['pending'] == [names[0],names[2]]

            snapshot = Path(tmp)/'migration-backup.db'
            subprocess.check_call([binary,'--backup-db',db,snapshot])
            assert snapshot.stat().st_mode & 0o777 == 0o600
            db_before = conn.serialize()
            snapshot_before = snapshot.read_bytes()
            report = status(db,snapshot)
            assert report['ok'] and report['problems'] == []
            assert report['applied'] == [names[1]]
            assert report['reversed'] == [n for n in sorted(names) if n != names[1]]
            assert report['pending'] == [names[0],names[2]]
            assert conn.serialize() == db_before
            assert snapshot.read_bytes() == snapshot_before

            missing = Path(tmp)/'missing-backup.db'
            report = status(db,missing,ok=False)
            assert report and not report['ok'] and any('backup' in p for p in report['problems'])
            assert not missing.exists()
            report = status(db,db,ok=False)
            assert report and not report['ok'] and any('live database' in p for p in report['problems'])
            link = Path(tmp)/'alias-backup.db'
            link.symlink_to(db)
            report = status(db,link,ok=False)
            assert report and not report['ok'] and any('backup' in p for p in report['problems'])
            link.unlink()
            hard = Path(tmp)/'hardlink-backup.db'
            os.link(db,hard)
            assert status(db,hard,ok=False) is None
            hard.unlink()
            empty = Path(tmp)/'empty-backup.db'
            empty.write_bytes(b'')
            empty.chmod(0o600)
            report = status(db,empty,ok=False)
            assert report and not report['ok'] and any('empty' in p for p in report['problems'])
            bad = Path(tmp)/'not-sqlite-backup.db'
            bad.write_bytes(b'not a sqlite database')
            bad.chmod(0o600)
            report = status(db,bad,ok=False)
            assert report and not report['ok'] and any('SQLite' in p for p in report['problems'])
            public = Path(tmp)/'public-backup.db'
            shutil.copyfile(snapshot,public)
            public.chmod(0o644)
            report = status(db,public,ok=False)
            assert report and not report['ok'] and any('private' in p for p in report['problems'])
            corrupt = Path(tmp)/'corrupt-backup.db'
            shutil.copyfile(snapshot,corrupt)
            data = corrupt.read_bytes()
            corrupt.write_bytes(data[:len(data)//2])
            corrupt.chmod(0o600)
            report = status(db,corrupt,ok=False)
            assert report and not report['ok'] and report['problems']
            old = Path(tmp)/'old-schema-backup.db'
            shutil.copyfile(snapshot,old)
            with sqlite3.connect(old) as c:
                c.execute("update meta set value='33' where key='schema_version'")
                c.commit()
            old.chmod(0o600)
            old_before = old.read_bytes()
            report = status(db,old,ok=False)
            assert report and not report['ok'] and any('schema' in p for p in report['problems'])
            assert old.read_bytes() == old_before
            missing_db = Path(tmp)/'missing-native.db'
            assert status(missing_db,ok=False) is None and not missing_db.exists()
            linked_db = Path(tmp)/'linked-native.db'
            linked_db.symlink_to(db)
            assert status(linked_db,ok=False) is None
            linked_db.unlink()
            print('PASS:',len(names),'registry migrations, no-op repeat, reverse, rollback, reapply and read-only status/backup preflight')
    finally:
        store.close()
