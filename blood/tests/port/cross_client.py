"""Fresh processes, synthetic stores, no implicit home or executable search."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'parity'))
from reader import ROOT, isolate, read


def native(*args, code=0, write=False, data=""):
    env = dict(HOME=str(home), PATH='')
    if write:
        env.update(CORTEX_BLOOD_WRITES='yes', CORTEX_BLOOD_SESSION='fixture')
    p = subprocess.run([ROOT/'cortex-bin', *args], capture_output=True, text=True,
                       input=data, cwd=home, env=env, timeout=10)
    assert p.returncode == code and not p.stderr, (args[0], p.returncode)
    return p.stdout


def search(path, query):
    return json.loads(native('--provider', 'cortex', path, query))


def teach(body):
    messages = [
        dict(jsonrpc='2.0', id=1, method='initialize'),
        dict(jsonrpc='2.0', id=2, method='tools/call',
             params=dict(name='memory_stage',arguments=dict(query=body))),
    ]
    data = ''.join(json.dumps(m)+'\n' for m in messages)
    replies = native('--mcp','--provider','cortex',db,write=True,data=data).splitlines()
    assert json.loads(replies[1])['result']['structuredContent'] == dict(status='pending',recallable=False)
    with closing(sqlite3.connect(db)) as conn:
        (pid,), = conn.execute("select proposal_id from memory_creation_proposals where status='pending'")
    assert not search(db,'workshop')['rows']
    native('--write-db',db,'review',pid,'remember',write=True)
    return pid


def shadow(path, word):
    # Run the reference on its own snapshot. Never open the candidate in Python's Store.
    copy = home/'oracle.db'
    native('--backup-db',path,copy)
    with closing(Store(copy)) as ref, closing(sqlite3.connect(path)) as observer:
        version = observer.execute('pragma data_version').fetchone()
        expected = [row['id'] for row in ref.fts_search(word)]
        assert expected and expected == [r['id'] for r in read(path,'fts',word)]
        assert expected == [r['id'] for r in search(path,word)['rows']]
        assert version == observer.execute('pragma data_version').fetchone()


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve()
    Store = isolate(str(home))
    db, other, project, checkpoint, restored = [home/(name+'.db') for name in
                                                ('primary','other','project','saved','restored')]
    for path in (db,other,project):
        native('--init-db',path)
    old = 'I prefer copper lanterns in the cedar workshop.'
    new = 'For workshop lighting my choice is violet bulbs.'
    # Built-in Hermes proposals have a different origin. Local review must not
    # impersonate an authorized builtin_memory reviewer.
    event = ('--provider-event','cortex',project,'add','user',old)
    assert native(*event,code=1) == ''
    assert native(*event,write=True) == 'PENDING\n'
    with closing(sqlite3.connect(project)) as conn:
        (pending,), = conn.execute("select proposal_id from memory_creation_proposals where status='pending'")
    native('--write-db',project,'review',pending,'remember',write=True,code=1)
    first = teach(old)
    shadow(db,'copper')
    assert json.loads(native('--db',db,'recall','copper','--json'))['count'] == 1
    for path in (other,project):
        assert not search(path,'cedar workshop')['rows']
    greeting = search(db,'hello')
    assert not greeting['rows'] and not greeting['evidence'] and not greeting['plan']['needs_memory']
    native('--write-db',db,'review',first,'undo',write=True)
    native('--write-db',db,'review',first,'reject',write=True)
    second = teach(new)
    assert json.loads(native('--db',db,'recall','violet','--json'))['count'] == 1
    assert json.loads(native('--db',db,'recall','copper','--json',code=1))['count'] == 0
    assert old not in json.dumps(search(db,'workshop'))
    assert len(search(db,'workshop')['rows']) == 1 and 'violet' in json.dumps(search(db,'workshop'))
    native('--write-db',db,'review',second,'undo',write=True)
    native('--write-db',db,'review',second,'reject',write=True)
    assert not search(db,'workshop')['rows']
    # Checkpoint AFTER withdrawal. Restoring an older snapshot would lose the decision.
    native('--backup-db',db,checkpoint)
    batch = [['remember','temp','Temporary synthetic compass.'],['archive','absent','manual']]
    assert native('--write-db',db,'batch','atomic',json.dumps(batch),code=1) == ''
    assert not read(db,'get','temp')
    native('--write-db',db,*batch[0])
    assert read(db,'get','temp')
    native('--restore-db',checkpoint,db,code=1)
    assert read(db,'get','temp')
    native('--restore-db',checkpoint,restored)
    assert not read(restored,'get','temp')
    for path in (db,restored):
        assert not search(path,'cedar workshop')['rows']
        assert json.loads(native('--db',path,'recall','workshop','--json',code=1))['count'] == 0
        with closing(sqlite3.connect(path)) as conn:
            assert conn.execute('pragma integrity_check').fetchall() == [('ok',)]
            assert not conn.execute('pragma foreign_key_check').fetchall()
    print('PASS reviewed provider events, shadow, restart, withdrawal and rollback')
