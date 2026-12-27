"""P-STO-03: independent writers, busy timeout, constraint rollback and corruption."""
from contextlib import closing
import json
import sqlite3
import subprocess
import time
from reader import isolate, read, Path, tempfile, ROOT
from refusal import invoke


def fails(error, fn):
    try:
        fn()
    except error as exc:
        return exc.sqlite_errorname
    raise AssertionError('expected '+error.__name__)


with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    root=Path(tmp)
    db=root/'native.db'
    invoke('--init-db',db)
    s=Store(root/'python.db')
    with closing(sqlite3.connect(db)) as n:
        n.execute('pragma foreign_keys=on')
        def attempt(conn, sql):
            with conn:
                conn.execute(sql)
        for sql in ["insert into meta values('schema_version','1')",
                    "insert into memories(id) values('partial')",
                    "insert into edges values('missing','other','related',0.1,1,'t','t')",
                    "insert into edges values('same','same','related',0.1,1,'t','t')"]:
            expected=fails(sqlite3.IntegrityError,lambda:attempt(s._conn,sql))
            assert expected==fails(sqlite3.IntegrityError,lambda:attempt(n,sql))
        trigger="CREATE TRIGGER stop BEFORE INSERT ON memory_features BEGIN SELECT RAISE(ABORT,'stop'); END"
        for c in (n,s._conn):
            c.execute(trigger)
            c.commit()
        text='The synthetic lantern uses a copper reflector.'
        assert fails(sqlite3.IntegrityError,lambda:s.add_memory(text))=='SQLITE_CONSTRAINT_TRIGGER'
        assert invoke('--write-db',db,'remember','fault',text,code=1)==''
        for c in (n,s._conn):
            for table in ('memories','memory_versions','memory_features','feature_stats','memory_fts',
                          'memory_recall_memberships','memory_write_decisions'):
                assert c.execute('select count(*) from '+table).fetchone()[0]==0
            c.execute('DROP TRIGGER stop')
            c.commit()
        assert s._conn.execute('pragma busy_timeout').fetchone()[0]==5000
        assert n.execute('pragma journal_mode').fetchone()[0]=='wal'
        def start(uid):
            return subprocess.Popen([ROOT/'cortex-bin','--write-db',db,'remember',uid,text+' '+uid],
                                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,env={'PATH':''})
        n.execute('begin immediate')
        n.execute("insert into meta values('pending','not committed')")
        writers=[start(uid) for uid in ('left','right')]
        time.sleep(0.15)
        assert all(p.poll() is None for p in writers)
        assert not read(db,'fts','lantern')
        n.rollback()
        for p in writers:
            assert p.communicate(timeout=8)==(b'OK\n',b'') and p.returncode==0
        assert {r['id'] for r in read(db,'fts','lantern')}=={'left','right'}
        with closing(sqlite3.connect(s.path)) as lock:
            lock.execute('begin immediate')
            n.execute('begin immediate')
            p=start('blocked')
            assert fails(sqlite3.OperationalError,lambda:s.add_memory(text))=='SQLITE_BUSY'
            assert p.communicate(timeout=3)==(b'',b'') and p.returncode==1
            n.rollback()
        assert not read(db,'get','blocked')
        # Refresh Python SQLite's cached FTS metadata after the external commits.
        assert len(n.execute("select rowid from memory_fts where memory_fts match 'lantern'").fetchall())==2
        assert n.execute('pragma integrity_check').fetchall()==[('ok',)]
        with closing(sqlite3.connect(db)) as fresh:
            assert fresh.execute('pragma integrity_check').fetchall()==[('ok',)]
    batch=['--write-db',db,'batch','atomic']
    records=[['remember','pending','A fictional orchid station holds an orange umbrella.'],
             ['correct','pending','The orchid station now holds a gold umbrella.']]
    with s.transaction():
        uid,_=s.add_memory(records[0][2],source_type='blood_local')
        assert s.correct_memory(uid,records[1][2])
    assert invoke(*batch,json.dumps(records))=='OK\n'
    fields=('reason','state','content','confidence')
    def project(rows):
        return [tuple(r[f] for f in fields) for r in rows]
    assert project(read(db,'versions','pending'))==project(s.versions(uid))
    try:
        with s.transaction():
            assert s.set_state(uid,'archived')
            if not s.correct_memory('absent','Missing record.'):
                raise LookupError
    except LookupError:
        pass
    assert invoke(*batch,json.dumps([['archive','pending','manual'],['correct','absent','Missing record.']]),code=1)==''
    assert project(read(db,'versions','pending'))==project(s.versions(uid))
    credential='sk-'+'x'*32
    encoded=json.dumps([['archive','pending','manual'],['remember','rejected',credential]]).replace('sk-',r'\u0073k-')
    assert invoke(*batch,encoded,code=1)=='REFUSED\n'
    assert not read(db,'get','rejected') and read(db,'get','pending')[0]['state']=='active'
    print('Nested commit, outer rollback and decoded credential refusal PASS')
    s.close()
    for i,content in enumerate([b'not a SQLite database'*40,db.read_bytes()[:-4096]]):
        bad=root/f'bad{i}.db'
        ref=root/f'ref{i}.db'
        ref.write_bytes(content)
        bad.write_bytes(content)
        bad.chmod(0o600)
        assert fails(sqlite3.DatabaseError,lambda:Store(ref)) in ('SQLITE_NOTADB','SQLITE_CORRUPT')
        read(bad,'fts','lantern',reject=True)
        assert invoke('--write-db',bad,'remember','x',text,code=1)==''
        assert bad.read_bytes()==content
    print('Constraints, trigger rollback, WAL read, two writers, busy timeout, malformed/truncated stores PASS')
