"""P-STO-01: run the same mutations on two stores. Normalize only IDs and clocks."""
from reader import isolate, read, Path, tempfile
from refusal import invoke
import sqlite3
import os


def compare(c, n, ids):
    clocks = {'created_at','updated_at','observed_at','system_to','system_from','last_reinforced_at',
              'corrected_at','imported_at','modified_at','last_seen_at'}
    generated = {'evidence_key','evidence_id','recall_set_id','decision_id','event_id'}
    def rows(conn, table, mapping):
        result = []
        for row in conn.execute('SELECT * FROM '+table):
            item = {k: (v is not None if k in clocks else mapping.get(v,v))
                    for k,v in dict(row).items() if k not in generated}
            if table in ('edges','edge_evidence'):
                item['src_id'],item['dst_id']=sorted((item['src_id'],item['dst_id']))
            result.append(item)
        return sorted(result,key=str)
    for table in ('memories','memory_versions','edges','edge_evidence','memory_context_terms',
                  'memory_features','feature_stats','memory_fts','memory_presentations',
                  'memory_recall_memberships','lifecycle_events','reconsolidation_events',
                  'access_log','memory_write_decisions','document_sources','document_chunks'):
        expected,actual=rows(c,table,ids),rows(n,table,{})
        assert len(expected)==len(actual),(table,len(expected),len(actual))
        for x,y in zip(expected,actual):
            assert x==y,(table,{k:(x[k],y[k]) for k in x if x[k]!=y[k]})
    assert not list(n.execute('pragma foreign_key_check'))
    assert n.execute('pragma integrity_check').fetchone()[0]=='ok'


def exercise(tmp):
    Store=isolate(tmp)
    db=Path(tmp)/'native.db'
    s=Store(Path(tmp)/'oracle.db')
    assert invoke('--init-db',db)=='OK\n'
    ids={}
    inv={}
    count=0
    def event(op,key,text):
        nonlocal count
        if op.startswith('remember'):
            scope={'project':key.split(':')[0]} if ':' in key else {}
            mid,fresh=s.add_memory(text,source_type='blood_local',scope=scope)
            if fresh:
                ids[mid]=key
                inv[key]=mid
            else:
                assert key not in inv
        elif op=='link':
            assert s.add_edge(inv[key],inv[text],'related')
        elif op=='correct':
            assert s.correct_memory(inv[key],text)
        else:
            assert s.set_state(inv[key],{'archive':'archived','restore':'active'}[op])
        assert invoke('--write-db',db,op,key,text)=='OK\n'
        count+=1
        with sqlite3.connect(db) as n:
            n.row_factory=sqlite3.Row
            compare(s._conn,n,ids)
    for project in ['Amber','Blue']:
        a,b=project+':a',project+':b'
        event('remember-project',a,'The orchid station uses a copper umbrella.')
        event('remember-project',b,'The violet greenhouse uses a silver lantern.')
        event('remember-project',project+':copy','The ORCHID station uses a copper umbrella.')
        os.environ.pop("CORTEX_BLOOD_PROJECT",None)
        assert invoke('--write-db',db,'link',a,b,code=1)==''
        os.environ["CORTEX_BLOOD_PROJECT"]="unrelated"
        assert invoke('--write-db',db,'archive',a,'manual',code=1)==''
        os.environ["CORTEX_BLOOD_PROJECT"]=project
        event('link',a,b)
        event('link',b,a)
        event('correct',a,'The orchid station now uses a blue umbrella.')
        event('archive',a,'manual')
        event('archive',a,'manual')
        event('restore',a,'manual')
        event('correct',a,'The orchid station now uses a gold umbrella.')
    os.environ.pop("CORTEX_BLOOD_PROJECT")
    event('remember',"user's id",'The lake station runs a portable sqlite database server.')
    for op,key,value in [('link','Amber:a','Blue:a'),('link','Blue:b','Blue:b'),
                         ('archive','absent','manual'),('correct','absent','Missing record.'),
                         ('remember','Blue:a','An unrelated entry cannot replace this record.')]:
        assert invoke('--write-db',db,op,key,value,code=1)==''
    assert not s.set_state('absent','archived') and not s.correct_memory('absent','Missing record.')
    assert not s.add_edge(inv['Blue:b'],inv['Blue:b'],'related')
    assert read(db,'get','absent')==[]
    s.close()
    # Cross-open the native rows and compare direct API reads, including clocks.
    s=Store(db)
    for uid in inv:
        assert read(db,'get',uid)==[s.get_memory(uid)]
        assert read(db,'versions',uid)==s.versions(uid)
        assert read(db,'neighbors',uid)==s.neighbors([uid])
    for q in ('umbrella','silver','portable','copper'):
        assert {r['id'] for r in read(db,'fts',q)}=={r['id'] for r in s.fts_search(q)}
    assert invoke('--migrate',db,'apply','0003_memories_retention_class_column','--assume-copy')=='OK\n'
    assert read(db,'get',uid)==[s.get_memory(uid)]
    s.close()
    print(count,'events, two projects, duplicate, history, indexes, rollback, edges, reopen PASS')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        exercise(tmp)
