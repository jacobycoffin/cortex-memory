"""Read-only counterparts of storage inventory operator queries."""
from reader import add, read, isolate, Path, tempfile
import importlib
import json


with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    s=Store(Path(tmp)/'reports.db')
    db=s.path
    db.chmod(0o600)
    c=s._conn
    core,headers,backfill,promotion=[importlib.import_module('_cortex_bench_src.'+name)
                                    for name in ('core_backup','vault_header','backfill','promotion')]
    def check():
        before=c.execute('pragma data_version').fetchone()[0]
        assert read(db,'core-members')==core.collect(s)
        assert read(db,'vault-headers')==[headers.report(s)]
        assert read(db,'backfill-plan')==[backfill.plan(s)]
        for model in ['test','test#short']:
            assert read(db,'missing-embeddings',model)==s.memory_ids_missing_embeddings(model)
            assert read(db,'missing-short-embeddings',model)==s.memory_ids_missing_short_embeddings(model)
        assert c.execute('pragma data_version').fetchone()[0]==before
    def compare_export():
        before=c.serialize()
        lines=core.export(s,max_chars=0).text.split('```json')[0].splitlines()
        lengths=[len(line) for line in lines if line.startswith('- [')]
        limits={0,-1,1,20000}
        for i in range(1,len(lengths)+1):
            edge=sum(lengths[:i])+i-1
            limits.update((edge-1,edge,edge+1))
        for limit in sorted(limits):
            expected=core.export(s,max_chars=limit)
            actual,=read(db,'core-export',str(limit))
            assert actual['text'].split('```json')[0]==expected.text.split('```json')[0],actual
            assert core.parse(actual['text'])==core.parse(expected.text)
            assert json.loads(actual['text'].split('```json')[1].split('```')[0])==json.loads(expected.text.split('```json')[1].split('```')[0])
        assert read(db,'core-export')==read(db,'core-export','20000')
        assert c.serialize()==before
    compare_export()
    check()
    a=add(s,'Vault note: Orchid Path: Orchid.md Section: Orchid - A copper handle.')
    b=add(s,'Vault note: Lantern Path: Lantern.md Section: Lantern Previous design.')
    d=add(s,'The meadow garden has a violet umbrella.')
    s.set_pinned(a,True)
    s.set_state(d,'archived')
    check()
    promotion.promote(s,b,by='fixture',reason='synthetic',check_conflicts=False)
    with s.transaction() as conn:
        conn.execute("insert into backfill_marks values(?,'scope','2025-01-01')",(a,))
        conn.execute("insert into memory_embeddings values(?,'test',1,zeroblob(4),'2025-01-01')",(a,))
        conn.execute("insert into memory_embeddings values(?,'test#short',1,zeroblob(4),'2025-01-01')",(b,))
    backfill.set_schema_version(s,2)
    check()
    for ids in [[],[a,b,d,a,'absent']]:
        assert read(db,'texts',json.dumps(ids))==[{r['id']:r['content'] for r in s.get_memories(ids)}]
        assert read(db,'short-texts',json.dumps(ids))==[s.short_form_texts(ids)]
    read(db,'core-export',reject=True)  # reference rows are never portable
    s.set_pinned(a,False)
    s.set_state(b,'archived')
    a=add(s,'The orchard design uses “blue” shutters and a copper handle.')
    b=add(s,'The nursery uses a "cedar" gate.')
    s.set_pinned(a,True)
    promotion.promote(s,b,by='fixture',reason='synthetic',check_conflicts=False)
    with s.transaction() as conn:
        conn.execute("update memories set approval_state='operator_approved',last_used_at='2026-01-01T00:00:00Z' where id in (?,?)",(a,b))
    compare_export()
    for bad in ('1x','1.5','+','1000000000'):
        read(db,'core-export',bad,reject=True)
    for column,value in (('scope_json','{"channel":"private"}'),('approval_state','unreviewed'),
                         ('content','A token'+'=fixture-only'),('content','unsafe ```json'),
                         ('content','hidden\nparagraph'),('valid_to','2001-01-01')):
        old=c.execute('select '+column+' from memories where id=?',(a,)).fetchone()[0]
        with s.transaction() as conn:
            conn.execute('update memories set '+column+'=? where id=?',(value,a))
        read(db,'core-export',reject=True)
        with s.transaction() as conn:
            conn.execute('update memories set '+column+'=? where id=?',(old,a))
    compare_export()
    with s.transaction() as conn:
        conn.execute("update memory_recall_memberships set revoked_at='2025-01-01' where memory_id=?",(b,))
    read(db,'core-export',reject=True)
    s.close()
    print('Core members, vault headers, backfill plan, full and short embedding inputs PASS')
