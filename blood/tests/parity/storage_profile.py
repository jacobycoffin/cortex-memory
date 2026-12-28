"""One synthetic private profile, two adapters and reversible evidence."""
from reader import Path, tempfile, isolate, read, json
from refusal import invoke
import sqlite3
import os

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src.store import content_hash
    from _cortex_bench_src.semantics import semantic_features
    db=Path(tmp)/'owner.db'
    invoke('--init-db',db)
    def write(*args,code=0):
        assert invoke('--write-db',db,*args,code=code)==('' if code else 'OK\n')
    assert read(db,'profile')==[]
    for _ in range(2):
        write('bind-profile','one','lab')
    write('bind-profile','two','lab',code=1)
    write('bind-profile','one','other',code=1)
    assert read(db,'profile')==[dict(owner='one',profile='lab')]
    row=dict(owner='one',profile='lab',adapter='hermes',channel='Amber',source_ref='turn-42',
             session='synthetic',kind='semantic',content='Straße\u2003CAFÉ Σίσυφος 東京 🧭 école lantern.',until='')
    due='2099-01-02T03:04:05Z'
    with sqlite3.connect(db) as c:
        for change in [dict(owner='two'),dict(profile='other'),dict(kind='working'),dict(kind='episode'),
                       dict(kind='prospective',until='yesterday'),dict(until=due),dict(extra='reject')]:
            before=c.serialize()
            write('remember-record','invalid',json.dumps(row|change),code=1)
            assert before==c.serialize()
        for kind in ['semantic','procedure','episode','prospective']:
            entry=row|dict(kind=kind,content=kind+' '+row['content'],adapter='mac' if kind=='procedure' else 'hermes',
                           until=due if kind in ('episode','prospective') else '')
            write('remember-record',kind,json.dumps(entry))
            stored,=read(db,'get',kind)
            assert stored['kind']==kind and stored['scope']=={'channel':'Amber'}
            assert stored['source_type']=='adapter:'+entry['adapter'] and stored['source_ref']=='turn-42'
            assert stored['valid_to']==(due if kind=='episode' else None)
            assert stored['content_hash']==content_hash(entry['content'])
            got=dict(c.execute('select feature,weight from memory_features where memory_id=?',(kind,)))
            want=semantic_features(entry['content'])
            assert got==want,(got.keys()-want.keys(),want.keys()-got.keys())
        assert c.execute('select memory_id,due_at,status from prospective_items').fetchall()==[('prospective',due,'open')]
        original,=read(db,'versions','semantic')
        write('archive','episode','manual',code=1)
        os.environ['CORTEX_BLOOD_CHANNEL']='Blue'
        write('revert-version','semantic',str(original['version_id']),code=1)
        os.environ['CORTEX_BLOOD_CHANNEL']='Amber'
        write('correct','semantic','The new copper lantern uses a green lens.')
        write('revert-version','procedure',str(original['version_id']),code=1)
        write('revert-version','semantic',str(original['version_id']))
        versions=read(db,'versions','semantic')
        assert len(versions)==3 and sum(v['system_to'] is None for v in versions)==1
        assert read(db,'get','semantic')[0]['content']==original['content']
        write('archive','episode','manual')
        write('restore','episode','manual')
        assert read(db,'get','episode')[0]['valid_to']==due
        os.environ.pop('CORTEX_BLOOD_CHANNEL')
        write('remember-project','Straße:1','École workshop uses a silver lantern.')
        assert ('strasse',) in c.execute("select term_value from memory_context_terms where term_type='scope'")
        write('remember','plain','The north telescope has a copper lens.')
        write('remember','other','The south telescope has a gold lens.')
        write('remember','plain','The south telescope has a gold lens.',code=1)
        assert c.execute("select sum(duplicate_count) from memories").fetchone()[0]==0
    snap=Path(tmp)/'snapshot.db'
    invoke('--backup-db',db,snap)
    Store(snap).close()
    assert read(snap,'profile')==read(db,'profile')
    print('PASS profile binding, typed lifetimes, provenance, Unicode indexes and reversible revisions')
