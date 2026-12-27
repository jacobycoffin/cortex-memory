"""Derive fresh DDL from an empty, pinned Cortex store. No runtime dependency."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
from python_arm import _cortex_modules


def schema(conn):
    return conn.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name").fetchall()


def isolate(home):
    os.environ.update(HOME=home, HERMES_HOME=home, CORTEX_HOME=home, CORTEX_DB=home+'/test.db',
                      CORTEX_SEMANTIC_WEIGHT='0', CORTEX_PRELOAD='0',
                      CORTEX_MODEL_DIR=home+'/missing', CORTEX_PYDEPS=home+'/missing',
                      CORTEX_LIVE_DISCOVERY='0')
    assert subprocess.check_output(['git','-C',os.environ['CORTEX_SRC'],'rev-parse','HEAD'],text=True).strip() == 'd084c8c95cda32f751a461fd72f43150e3ccfbcd'
    return _cortex_modules()[0]


def ddl(conn):
    shadows = {r[1] for r in conn.execute('PRAGMA table_list') if r[2] == 'shadow'}
    queries = [sql for name,sql in conn.execute("SELECT name,sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT LIKE 'sqlite_%' ORDER BY rowid") if name not in shadows]
    assert conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()[0] == '34'
    objects = queries
    seeds = {}
    now = "strftime('%Y-%m-%dT%H:%M:%f+00:00','now')"
    uuid = "lower(hex(randomblob(4))||'-'||hex(randomblob(2))||'-4'||substr(hex(randomblob(2)),2)||'-'||substr('89ab',1+(random()&3),1)||substr(hex(randomblob(2)),2)||'-'||hex(randomblob(6)))"
    for table in ('meta','memory_neighborhoods','memory_recall_sets','memory_recall_set_events'):
        queries = seeds[table] = []
        cur = conn.execute('SELECT * FROM '+table+' ORDER BY rowid')
        names = [col[0] for col in cur.description]
        for row in cur:
            values = []
            for key,value in zip(names,row):
                if key in ('created_at','activated_at'):
                    values.append(now)
                elif key == 'recall_set_id' and table.endswith('_events'):
                    values.append("(SELECT recall_set_id FROM memory_recall_sets WHERE status='active')")
                elif key in ('recall_set_id','event_id'):
                    values.append(uuid)
                else:
                    values.append(conn.execute('SELECT quote(?)',(value,)).fetchone()[0])
            queries.append(f"INSERT INTO {table}({','.join(names)}) VALUES({','.join(values)})")
    def function(name, statements):
        body = ''.join('    sql.push('+json.dumps(q+';\n', ensure_ascii=False).replace('$',r'\$')+')\n' for q in statements)
        return f'fn {name}() -> str {{\n    let sql = ""\n' + body + '    sql\n}\n'
    return ('namespace cortex\n\n// Fresh DDL from d084c8c95. Regenerate with tests/parity/schema.py --emit.\n'
            + function('schema_objects', objects)
            + function('schema_markers', seeds['meta'])
            + function('schema_roots', seeds['memory_neighborhoods'])
            + function('schema_baseline', seeds['memory_recall_sets'] + seeds['memory_recall_set_events'])
            + 'fn fresh_schema() -> str {\n    "${schema_objects()}${schema_markers()}${schema_roots()}${schema_baseline()}"\n}\n')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        Store = isolate(tmp)
        path = Path(tmp)/'oracle.db'
        Store(path).close()
        with sqlite3.connect(path) as conn:
            source = ddl(conn)
            if sys.argv[1:] == ['--emit']:
                (ROOT/'schema.blood').write_text(source)
            assert (ROOT/'schema.blood').read_text() == source
            print('schema objects:',len(schema(conn)), 'DDL bytes:',len(source.encode()))
            if sys.argv[1:] == ['--emit']:
                sys.exit(0)
            binary = ROOT/'cortex-bin'
            db = Path(tmp)/'native.db'
            args = [binary,'--init-db',db]
            assert subprocess.check_output(args,env={'PATH':tmp}) == b'OK\n'
            assert db.stat().st_mode & 0o777 == 0o600
            original = db.read_bytes()
            for target in (db, Path(tmp)/'link'):
                if target != db:
                    target.symlink_to(db)
                assert subprocess.run([binary,'--init-db',target]).returncode == 1
                assert original == db.read_bytes()
            with sqlite3.connect(db) as native:
                assert schema(native) == schema(conn)
                assert native.execute('pragma integrity_check').fetchall() == [('ok',)]
                assert not native.execute('pragma foreign_key_check').fetchall()
                assert ddl(native) == source
                for table,kind in conn.execute('select name,type from pragma_table_list'):
                    if kind != 'table' or table.startswith('sqlite_'):
                        continue
                    count = f'SELECT count(*) FROM "{table}"'
                    assert native.execute(count).fetchone() == conn.execute(count).fetchone(), table
                assert native.execute('SELECT count(*) FROM memory_recall_sets JOIN memory_recall_set_events USING(recall_set_id)').fetchone()==(1,)
            store = Store(db)
            try:
                mid, created = store.add_memory('A violet lantern hangs in the west shed.', source_type='benchmark', source_category='TOOL_VERIFIED', storage_policy='explicit')
                assert created
            finally:
                store.close()
            with sqlite3.connect(db) as reopened:
                assert schema(reopened) == schema(conn)
                assert reopened.execute('select content from memories where id=?',(mid,)).fetchone() == ('A violet lantern hangs in the west shed.',)
                assert not reopened.execute('pragma foreign_key_check').fetchall()
            print('fresh v34 DDL, seeds, private creation, refusal, integrity, Python reopen and write passed')