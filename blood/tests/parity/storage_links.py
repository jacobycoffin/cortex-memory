"""Explicit links in two synthetic notes. No automatic evidence removal."""
import sqlite3
from reader import Path, tempfile, isolate, json
from refusal import invoke

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src.vault import VaultIndexer
    root=Path(tmp)/'notes'
    root.mkdir()
    db=Path(tmp)/'native.db'
    invoke('--init-db',db)
    source=root/'Lantern.md'
    source.write_text('# Lantern\nThe garden lantern uses a silver [[Reflector]] for light.\n')
    dest=root/'Reflector.md'
    dest.write_text('# Reflector\nThe workshop mirror has an adjustable wooden frame.\n')
    oracle=Store(Path(tmp)/'oracle.db')
    index=VaultIndexer(oracle,root)
    def call(*args,code=0):
        raw=invoke('--db',db,'vault-index',root,*args,code=code)
        if code==0:
            return json.loads(raw)
    def proof(c):
        row,=c.execute('''select a.source_path,b.source_path,v.evidence_type,v.evidence_key,
            v.summary,v.source_ref,e.weight,e.evidence_count,v.metadata_json
            from edges e join edge_evidence v using(src_id,dst_id,relation)
            join document_chunks a on a.memory_id=e.src_id join document_chunks b on b.memory_id=e.dst_id
            where e.relation='vault_link' ''')
        return (*tuple(row)[:-1],json.loads(row[-1]))
    with sqlite3.connect(db) as c:
        assert call()==dict(index.plan()[1],applied=False)
        c.execute("create trigger stop before insert on edges begin select raise(ignore); end")
        c.commit()
        before=c.serialize()
        call('--apply',code=2)
        assert c.serialize()==before
        c.execute('drop trigger stop')
        assert index.apply()['vault_links_created']==call('--apply')['vault_links_created']==1
        assert proof(c)==proof(oracle._conn)
        with c:
            c.execute("update edges set weight=0.67")
        before=c.serialize()
        assert call('--apply')['vault_links_created']==0
        assert c.serialize()==before
        c.executescript("""
            create table legal_holds(memory_id text,released_at text);
            insert into legal_holds select dst_id,null from edges;
            delete from edge_evidence;
            delete from edges;
        """)
        before=c.serialize()
        call('--apply',code=2)
        assert c.serialize()==before
        c.execute("drop table legal_holds")
        assert call('--apply')['vault_links_created']==1
        before=c.serialize()
        other=root/'Ambiguous.md'
        other.write_text(dest.read_text())
        call('--apply',code=2)
        other.unlink()
        source.write_text('# Lantern\nThe lantern uses a simple green enclosure.\n')
        call('--apply',code=2)
        assert c.serialize()==before
    oracle.close()
    print('PASS explicit vault evidence, repeat, weight preservation, ambiguous and stale link rollback')
