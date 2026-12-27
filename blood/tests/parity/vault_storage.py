"""P-STO-05: no real vault paths; give Blood only the note bytes and a relative name."""
import importlib
import sqlite3
from reader import isolate, read, Path, tempfile
from refusal import invoke, samples
from crud import compare


with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    db=Path(tmp)/'native.db'
    assert invoke('--init-db',db)=='OK\n'
    store=Store(Path(tmp)/'oracle.db')
    folder=Path(tmp)/'notes'
    folder.mkdir()
    path=folder/'Orchid.md'
    v=importlib.import_module('_cortex_bench_src.vault').VaultIndexer(store,folder)
    note=('# Orchid\nThe orchid station has an elaborate green ventilation cabinet.\n'
          '# Lantern\nThe lantern station has a silver oil reservoir for regular use.\n')
    changed=note.replace('silver','copper')
    import json
    scan_db=Path(tmp)/'scan.db'
    assert invoke('--init-db',scan_db)=='OK\n'
    def command(*args):return json.loads(invoke('--db',scan_db,'vault-index',folder,*args))
    ids={}
    with sqlite3.connect(db) as n:
        n.row_factory=sqlite3.Row
        for i,raw in enumerate([note,note,changed,changed]):
            path.write_text(raw)
            expected={**v.plan()[1],'applied':False}
            assert command()==expected,(command(),expected)
            result=v.apply()
            got=command('--apply')
            for k in ('db_bytes','db_path'):
                for obj in (got,result):obj['stats'].pop(k)
            assert got==result,[(k,got[k],result[k]) for k in got if got[k]!=result[k]]
            assert result['memories_updated']==int(i==2)
            before=n.execute('pragma data_version').fetchone()[0]
            assert invoke('--write-db',db,'vault-note',path.name,raw)=='OK\n'
            assert (before==n.execute('pragma data_version').fetchone()[0])==(i in (1,3))
            if not ids:
                ids={a['memory_id']:b['memory_id'] for a,b in zip(store.document_chunks(path.name),
                     n.execute('select * from document_chunks order by ordinal'))}
            compare(store._conn,n,ids)
        assert sorted(len(read(db,'versions',uid)) for uid in ids.values())==[1,2]
        assert not read(db,'fts','silver') and len(read(db,'fts','copper'))==1
        args=['--write-db',db,'vault-note',path.name]
        assert invoke(*args,changed.split('# Lantern')[0],code=1)==''
        assert invoke(*args,changed+samples[0],code=1)=='REFUSED\n'
        assert n.execute('select count from secret_refusals').fetchone()[0]==1
        compare(store._conn,n,ids)
    with sqlite3.connect(scan_db) as check:
        before=check.execute('pragma data_version').fetchone()[0]
        link=folder/'Other.md'
        link.symlink_to(path)
        invoke('--db',scan_db,'vault-index',folder,'--apply',code=2)
        link.unlink()
        path.unlink()
        assert command()['chunks_archive']==2
        invoke('--db',scan_db,'vault-index',folder,'--apply',code=2)
        assert check.execute('pragma data_version').fetchone()[0]==before
        path.write_text(changed+samples[0]);link.write_text(note)
        invoke('--db',scan_db,'vault-index',folder,'--apply',code=2)
        assert check.execute('select count from secret_refusals').fetchone()==(1,)
        assert check.execute('select count(*) from memories').fetchone()==(2,)
    store.close()
    print('VaultIndexer: unchanged no-op, stable IDs, one revised section, rollback and refusal PASS')
