"""Paired synthetic name-only retrieval and native access controls."""
from reader import Path, tempfile, json, read, isolate, _cortex_modules, math

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'entities.db'
    store=isolate(tmp)(db)
    db.chmod(0o600)
    engine=_cortex_modules()[1](store,semantic_weight=0,semantic_model_id=None)
    engine.density_budget_enabled=False
    ids=[]
    for body,names in [('The telescope uses a brass mirror.', ['Orchid Hill','Lantern']),
                       ('An old silver key opens the turnstile.', ['Orchid']),
                       ('The windmill has wooden gears.', ['2025-02-14','XY','Ash › Hill','123'])]:
        uid,fresh=store.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',
            approval_state='operator_approved',storage_policy='explicit',entities=names)
        assert fresh
        ids.append(uid)
    queries=['Orchid','ORCHID HILL','Orchid-Hill','Lantern','Orchidaceous','123','XY','2025-02-14','Ash Hill','the brass mirror Lantern','how is Orchid Hill set up?']
    for q in queries:
        hits=engine.search(q,graph_depth=0,limit=10,token_budget=1000000)
        got=read(db,'rank',q)
        assert [x['id'] for x in got]==[h.memory['id'] for h in hits],q
        for row,h in zip(got,hits):
            assert math.isclose(row['score'],h.score,abs_tol=1e-6),(q,row,h)
        if q in ('ORCHID HILL','Orchid-Hill','Lantern'):
            assert [h.memory['id'] for h in hits]==[ids[0]] and hits[0].components['entity_boost']==0.1
    from reader import ROOT,subprocess
    for argv in [('--read-db',db,'rank','Lantern'),*[('--db',db,'search',q) for q in ('Lantern','ORCHID HILL','Orchid-Hill','Orchid','the brass mirror Lantern')]]:
        result=subprocess.run([ROOT/'cortex-bin',*argv],env=dict(HOME=tmp,PATH='',CORTEX_BLOOD_TRACE='stderr'),capture_output=True,text=True,timeout=8,check=True)
        assert all(v not in result.stderr for v in ids+['Lantern','Orchid','mirror',tmp])
        expected=engine.search(argv[-1],graph_depth=int(argv[0]=='--db'),limit=10,token_budget=900)
        if argv[0]=='--db':
            row,=json.loads(result.stdout)
            want=expected[0].as_dict()
            assert row==want,(argv[-1],[(k,row['components'].get(k),v) for k,v in want['components'].items() if row['components'].get(k)!=v])
        trace=json.loads(result.stderr)
        selected,=[x for x in trace['candidates'] if x['decision']=='selected']
        for field in ('entity_anchored','entity_boost','entity_match'):
            assert math.isclose(selected['components'][field],expected[0].components[field],abs_tol=1e-8)
    c=store._conn
    for change in ("scope_json='{\"channel\":\"amber\"}'", "approval_state='unreviewed'", "state='archived'", "applicable_versions_json='[\"v1\"]'", "valid_to='2000-01-01'", "entities_json='[]'"):
        c.execute('update memories set '+change+' where id=?',(ids[0],))
        c.commit()
        assert not read(db,'rank','Lantern'),change
        assert [x['id'] for x in read(db,'rank','Orchid Hill')]==[ids[1]],change
        c.execute("update memories set scope_json='{}',approval_state='operator_approved',state='active',applicable_versions_json='[]',valid_to=NULL,entities_json=? where id=?",(json.dumps(['Orchid Hill','Lantern']),ids[0]))
        c.commit()
        assert read(db,'rank','Lantern')
    with c:
        c.execute("update memory_recall_memberships set revoked_at='2025-01-01' where memory_id=?",(ids[0],))
    assert not read(db,'rank','Lantern')
    store.close()
    print(len(queries),'entity comparisons, private longer names, expiry, applicability, revocation passed')
