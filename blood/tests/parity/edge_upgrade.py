"""Recover only verifiable legacy edge reasons on an explicit private copy."""
import sqlite3
from reader import add, isolate, Path, tempfile, json
from refusal import invoke


def proof(db):
    evidence=[]
    for row in db.execute('select * from edge_evidence order by src_id,dst_id,relation,evidence_key'):
        item=dict(row)
        assert item.pop('created_at') and item.pop('evidence_id')
        item['metadata_json']=json.loads(item['metadata_json'])
        evidence.append(item)
    return evidence, [tuple(row) for row in db.execute('select * from edges order by 1,2,3')]


with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    origin=Path(tmp)/'oracle.db'
    copy=Path(tmp)/'private.db'
    store=Store(origin)
    ids=[add(store,f'Fictional observatory {word} uses a brass dial.') for word in ('violet','sage','rose','fern')]
    store.close()
    with sqlite3.connect(origin) as c, sqlite3.connect(copy) as n:
        copy.chmod(0o600)
        c.row_factory=n.row_factory=sqlite3.Row
        c.execute("update meta set value='33' where key='schema_version'")
        c.execute('delete from edge_evidence')
        c.execute('delete from edges')
        c.execute('update memories set supersedes_id=? where id=?',(ids[0],ids[1]))
        for uid,start,stop,color in zip(ids,['2010-01-01','2012-01-01','2013-01-01','2010-01-01'],['2012-01-01',None,None,None],['red','blue','gold','red']):
            c.execute("update memories set subject='dial',predicate='color',object_value=?,valid_from=?,valid_to=? where id=?",(color,start,stop,uid))
        for rel,targets in [('vault_link',[1,2,3]),('supersedes',[1,2]),('contradicts',[1,2,3]),('related',[1]),('co_observed',[1]),('co_used',[1,2])]:
            for target in targets:
                c.execute("insert into edges(src_id,dst_id,relation,created_at,last_reinforced_at) values(?,?,?,'2012','2013')",(ids[0],ids[target],rel))
        for i,kind in [(2,'legacy_unattributed'),(3,'operator')]:
            c.execute("insert into edge_evidence(evidence_id,src_id,dst_id,relation,evidence_type,evidence_key,summary,created_at) values(?,?,?,'vault_link',?,'prior','existing','2011')",(str(i),ids[0],ids[i],kind))
        for i in range(23):
            for j in range(3):
                c.execute('insert into usage_records(usage_id,task_id,memory_id,used,created_at) values(?,?,?,?,?)',(f'{i}-{j}',f'run-{i}',ids[j],j!=2,f'2012-01-{i+1:02d}'))
        c.commit()
        c.backup(n)
        Store(origin).close()
        expected=proof(c)
        assert len(expected[0])==26, len(expected[0])
        def upgrade(code):
            invoke('--migrate',copy,'apply','schema','--assume-copy',code=code)
        upgrade(0)
        assert proof(n)==expected, (len(proof(n)[0]),len(expected[0]))
        frozen=list(n.execute('select * from edge_evidence order by evidence_id'))
        upgrade(0)
        assert proof(n)==expected and list(n.execute('select * from edge_evidence order by evidence_id'))==frozen
        n.executescript("delete from edge_evidence; create trigger deny before insert on edge_evidence when new.relation='co_used' begin select raise(abort,'stop'); end;")
        before=n.serialize()
        upgrade(1)
        assert before==n.serialize()
        n.execute('drop trigger deny')
        n.execute("create trigger silent before insert on edge_evidence when new.relation='vault_link' begin select raise(ignore); end")
        before=n.serialize()
        upgrade(1)
        assert before==n.serialize()
        n.execute('drop trigger silent')
        n.execute('update usage_records set task_id=? where task_id=?',('sk-'+'x'*32,'run-22'))
        n.commit()
        before=n.serialize()
        upgrade(1)
        assert before==n.serialize()
    print('Legacy evidence matched: explicit links, reversed lineage, inclusive conflict, 20 shared uses, protected explanations, idempotence and rollback')
