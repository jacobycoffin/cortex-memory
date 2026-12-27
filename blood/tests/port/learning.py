"""Due floor and procedure diagnostics, no timer, activation or learning writes."""
from contextlib import closing
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'parity'))
from reader import add, isolate, read

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'learning.db'
    with closing(isolate(home)(db)) as store:
        from _cortex_bench_src import procedure_confidence as pc
        db.chmod(0o600)
        conn = store._conn
        due = add(store,'Return the brass compass before departure.')
        pin = add(store,'The luggage uses linen straps.')
        with conn:
            conn.execute("update memories set scope_json=?,importance=0 where id=?",
                         (json.dumps({'namespace':'pier'}),due))
            conn.execute("update memories set pinned=1,importance=1 where id=?",(pin,))
            conn.execute("""insert into prospective_items(memory_id,status,created_at,updated_at)
                            values(?,'due','2026','2026')""",(due,))
        pc._ensure(store)
        for i, verdict in enumerate(['withheld','withheld','offered','withheld'],1):
            with conn:
                conn.execute('insert into procedure_outcomes values(?,?,?,?)',
                             ('pack',pc.SUCCESS if i<4 else pc.FAILURE,f'2026-01-0{i}T00:00:00+00:00','fixture'))
            before = conn.serialize()
            report, = read(db,'procedure-report',json.dumps(['pack','2026-01-05T00:00:00+00:00']))
            assert report['validation'] == verdict
            assert 'compass' in read(db,'floor','["pier"]',1,120)
            assert 'compass' not in read(db,'floor','["shore"]',1,120)
            assert conn.serialize() == before
