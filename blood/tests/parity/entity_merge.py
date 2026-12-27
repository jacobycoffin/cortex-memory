"""Compare a native merge to the pinned transaction on the same synthetic rows."""
from reader import ROOT, Path, isolate, add, read, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as tmp:
    db = Path(tmp)/'entities.db'
    Store = isolate(tmp)
    from _cortex_bench_src import aliases, entity_merge
    oracle = Store(Path(tmp)/'python.db')
    native = Store(db)
    db.chmod(0o600)
    c = native._conn
    ids = []
    for i, names in enumerate([['Old Harbor','Pier','Bay'], ['The Blue_Bay!', 'Bay'], ['Pier']]):
        uid = add(native, f'The lighthouse log records buoy number {i}.')
        ids.append(uid)
        c.execute('UPDATE memories SET entities_json=? WHERE id=?',(json.dumps(names),uid))
        c.commit()
    for owner,label in [('Old Harbor','Blue Bay'),('Old Harbor','Dock'),('Bay','Dock'),('Bay','Marina')]:
        aliases.add(native,owner,label)
    entity_merge.ensure(native)
    c.backup(oracle._conn)
    def state(conn):
        return ([tuple(x) for x in conn.execute('SELECT * FROM entity_aliases ORDER BY entity_id,alias_key')],
                [(uid,body,json.loads(names)) for uid,body,names in conn.execute('SELECT id,content,entities_json FROM memories ORDER BY id')])
    initial = state(c)
    def call(op,arg,fail=False):
        p = subprocess.run([ROOT/'cortex-bin','--lifecycle',db,op,arg],env={'HOME':tmp,'PATH':''},capture_output=True,timeout=8)
        assert p.returncode==int(fail) and not p.stderr,(op,p.returncode,p.stderr)
        if fail:
            assert not p.stdout
            return
        return json.loads(p.stdout)[0]
    def merge(actor='reviewer',fail=False):
        return call('merge-entity',json.dumps(dict(source='Old Harbor',target='Bay',actor=actor)),fail)
    merge('',True)
    c.executescript("CREATE TRIGGER stop BEFORE INSERT ON entity_merges BEGIN SELECT RAISE(ABORT,'late'); END;")
    merge(fail=True)
    assert state(c)==initial
    c.executescript('DROP TRIGGER stop;')
    py = entity_merge.apply(oracle,'Old Harbor','Bay',by='reviewer')
    assert py['merged'],py
    result = merge()
    for key in ('aliases_moved','aliases_dropped','memories_touched'):
        assert result[key]==py[key]>0,(key,result,py)
    assert state(c)==state(oracle._conn)
    assert read(db,'resolve','Blue Bay')==['Bay']
    mid = result['merge_id']
    assert entity_merge.history(native)[0]['merge_id']==mid
    c.execute('UPDATE entity_aliases SET hits=hits+1 WHERE alias_key=?',('dock',))
    c.commit()
    stale = state(c)
    call('undo-entity',mid,True)
    assert state(c)==stale
    c.execute('UPDATE entity_aliases SET hits=hits-1 WHERE alias_key=?',('dock',))
    c.commit()
    c.executescript("CREATE TRIGGER protect BEFORE DELETE ON entity_aliases WHEN OLD.alias_key='marina' BEGIN SELECT RAISE(ABORT,'unrelated'); END;")
    assert call('undo-entity',mid)['undone']
    assert entity_merge.undo(oracle,py['merge_id'])['undone']
    assert state(c)==state(oracle._conn)==initial
    call('undo-entity',mid,True)
    assert state(c)==initial and read(db,'resolve','Blue Bay')==['Old Harbor']
    native.close()
    oracle.close()
    print('alias move, collision, folded memory lists, consent, late rollback, drift and single undo passed')
