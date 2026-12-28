"""Entirely synthetic upgrade, registry reversal, restore and identity fences."""
import importlib.util
import json
import sqlite3
import sys
from reader import ROOT, Path, add, isolate, read, tempfile
from refusal import invoke

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    # Load the current tree without changing the pinned oracle's imports.
    spec=importlib.util.spec_from_file_location('_storage_current',ROOT.parent/'__init__.py',
                                               submodule_search_locations=[str(ROOT.parent)])
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    from _storage_current.store import CortexStore as Current
    from _storage_current.core_backup import restore
    root=Path(tmp)
    db=root/'legacy.db'
    s=Store(db)
    uid=add(s,'The copper lantern uses a violet reservoir.')
    second=add(s,'The southern garden uses a green reservoir.')
    db.chmod(0o600)
    c=s._conn
    with c:
        c.execute("update memories set approval_state='operator_approved'")
        c.execute("update memories set scope_json=?,entities_json=?,context_mode='context_dependent' where id=?",
                  (json.dumps({'channel':'Straße'}),json.dumps(['CAFÉ','Ångström','café','長野']),uid))
        c.execute("update meta set value='21' where key='schema_version'")
        c.execute("delete from memory_features")
        c.execute("delete from memory_context_terms")
        c.execute("drop table memory_fts")
        c.execute("drop index idx_memories_role")
        c.execute("alter table memories drop column role_reviewed_at")
    def upgrade(code=0):
        invoke('--migrate',db,'apply','schema','--assume-copy',code=code)
    for target,op in [('memory_features','insert'),('memory_context_terms','insert'),('feature_stats','insert'),('meta','update')]:
        c.execute(f'create trigger silent before {op} on {target} begin select raise(ignore); end')
        c.commit()
        before=c.serialize()
        upgrade(1)
        assert before==c.serialize(),target
        c.execute('drop trigger silent')
    upgrade()
    upgrade()
    assert read(db,'fts','violet')
    terms=c.execute("select term_value from memory_context_terms where memory_id=?",(uid,))
    assert {row[0] for row in terms}=={'context_dependent','strasse','café','ångström','長野'}
    before=c.serialize()
    assert read(db,'missing-embedding-count','synthetic')==[2]
    assert read(db,'missing-short-embedding-count','synthetic')==[2]
    assert before==c.serialize()
    migration='0002_memory_retention_classes'
    invoke('--migrate',db,'apply',migration,'--assume-copy')
    c.execute("create trigger silent before update on schema_migrations begin select raise(ignore); end")
    c.commit()
    before=c.serialize()
    invoke('--migrate',db,'reverse',migration,'--assume-copy',code=1)
    assert c.serialize()==before
    c.execute('drop trigger silent')
    # Incomplete and inconsistent copies must never be published.
    for sql in ["delete from memory_fts","update feature_stats set document_frequency=999",
                "update memories set scope_json='[]'", "update memories set scope_json='{\"channel\":1,\"channel\":2}'"]:
        bad=root/'damaged.db'
        dest=root/'refused.db'
        with sqlite3.connect(bad) as copy:
            c.backup(copy)
            bad.chmod(0o600)
            copy.execute(sql)
        invoke('--restore-db',bad,dest,code=1)
        assert not dest.exists()
    # Current main fails closed on a legacy audience. The old oracle's
    # destructive normalization remains covered by upgrade.py.
    unknown=root/'unknown.db'
    with sqlite3.connect(unknown) as copy:
        c.backup(copy)
        unknown.chmod(0o600)
        copy.execute('pragma ignore_check_constraints=on')
        copy.execute("update memories set context_mode='unknown'")
        copy.commit()
        before=copy.serialize()
        try:
            Current(unknown).close()
        except sqlite3.IntegrityError:
            pass
        else:
            raise AssertionError('main accepted unknown mode')
        invoke('--migrate',unknown,'apply','schema','--assume-copy',code=1)
        assert before==copy.serialize()
    # A short, restricted, or archived ID cannot fall back to another body.
    current=Current(root/'current.db')
    c.backup(current._conn)
    for conn in (c,current._conn):
        with conn:
            conn.execute("insert into memories(id,content,content_hash,created_at,updated_at,observed_at,state) values('short','Other body','unique','2020','2020','2020','archived')")
    body=s.get_memory(second)['content']
    def missing(key):
        raw=json.dumps(dict(format_version=1,entries=[dict(id=key,content=body,pinned=True)]))
        result=restore(current,'```json\n'+raw+'\n```')
        assert result.missing and not result.restored
        assert read(db,'core-restore-plan',raw)==[dict(matched=0,missing=1,would_pin=0)]
    missing('short')
    missing(uid)
    for conn in (c,current._conn):
        with conn:
            conn.execute("update memories set content=?,state='active' where id='short'",(body,))
    missing('elsewhere')
    current.close()
    s.close()
    print('PASS composite legacy shape, ignored writes, damaged restores and current-main conflict checks')
