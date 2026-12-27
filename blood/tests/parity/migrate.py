"""P-STO-02: registry apply, repeat, reverse and atomic failure on v34."""
import importlib
from pathlib import Path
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
    try:
        with sqlite3.connect(db) as conn:
            initial = schema(conn)
            change('apply',names[0],False,False)
            change('reverse',names[0],False)
            change('apply',"not a migration",False)
            assert schema(conn) == initial
            for name in names:
                assert migrations.apply(store,name,assume_copy=True)['applied']
                change('apply',name)
                assert projection(conn) == projection(store._conn), (name,set(projection(conn)[0]) ^ set(projection(store._conn)[0]))
                ledger = conn.execute('select * from schema_migrations').fetchall()
                change('apply',name)
                assert ledger == conn.execute('select * from schema_migrations').fetchall()
            for name in reversed(names):
                migrations.reverse(store,name)
                change('reverse',name)
                assert projection(conn) == projection(store._conn), (name,set(projection(conn)[0]) ^ set(projection(store._conn)[0]))
                change('reverse',name,False)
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
            print('PASS:',len(names),'registry migrations, no-op repeat, reverse, rollback, reapply')
    finally:
        store.close()