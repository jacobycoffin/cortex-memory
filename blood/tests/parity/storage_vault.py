"""Nested notes stay inside the supplied synthetic tree."""
from reader import Path, isolate, tempfile, json
from refusal import invoke
import sqlite3

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src.vault import VaultIndexer
    root=Path(tmp)/'vault'
    folder=root/'Projects'/'Garden'
    folder.mkdir(parents=True)
    note=folder/'Orchid.md'
    body='# Orchid\n## Lamps\nA silver lantern uses a copper reflector in Zürich.\n### Glass\n'
    body+='The greenhouse uses ceramic glass panels from Straße ' * 14
    note.write_text(body)
    db=Path(tmp)/'copy.db'
    invoke('--init-db',db)
    oracle=Store(Path(tmp)/'oracle.db')
    importer=VaultIndexer(oracle,root,max_chars=400)
    def call(*args,code=0):
        raw=invoke('--db',db,'vault-index',root,'--max-chars','400',*args,code=code)
        if not code:
            return json.loads(raw)
    assert call()==dict(importer.plan()[1],applied=False)
    def projection(c):
        return list(map(tuple,c.execute('''select source_path,chunk_key,chunk_hash,heading,ordinal,
            content,content_hash,source_ref,kind,currentness_confidence,importance,volatility
            from document_chunks join memories on memory_id=id order by ordinal''')))
    with sqlite3.connect(db) as c:
        for text in (body,body.replace('silver','gold')):
            note.write_text(text)
            importer.apply()
            assert call('--apply')['audit']['ok']
            assert projection(c)==projection(oracle._conn)
        assert call()['unchanged_files']==1
        before=c.serialize()
        alias=Path(tmp)/'alias'
        alias.symlink_to(root)
        invoke('--db',db,'vault-index',alias/'Projects',code=2)
        assert before==c.serialize()
        (folder/'Alias').symlink_to(root)
        call('--apply',code=2)
        assert before==c.serialize()
        (folder/'Alias').unlink()
        note.write_text(body)
        c.execute("create trigger stop before insert on memory_versions begin select raise(abort,'stop'); end")
        c.commit()
        before=c.serialize()
        call('--apply',code=2)
        assert before==c.serialize()
    oracle.close()
    print('PASS nested paths, hierarchical headings, Unicode chunks, symlink and revision rollback')
