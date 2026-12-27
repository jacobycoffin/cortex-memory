"""Explicit valid-time windows, current supersession and dispute status."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, _cortex_modules

with tempfile.TemporaryDirectory() as tmp:
    db = Path(tmp)/'history.db'
    store = isolate(tmp)(db)
    db.chmod(0o600)
    from _cortex_bench_src import dispute, cognition
    def fact(color, start, end=None):
        return store.add_memory(f'The saffron turbine uses a {color} rotor.', source_type='benchmark',
            source_category='TOOL_VERIFIED', approval_state='operator_approved', storage_policy='explicit',
            valid_from=start, valid_to=end)[0]
    old = fact('green','2012-01-01','2017-12-31T23:59:59+00:00')
    new = fact('blue','2018-01-01')
    c = store._conn
    c.execute('UPDATE memories SET supersedes_id=? WHERE id=?',(old,new))
    c.commit()
    assert store.add_edge(new,old,'supersedes',evidence_type='manual')
    from _cortex_bench_src import cli
    import io,sys,contextlib
    from unittest.mock import patch
    def public(*opts):
        out=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory','--db',str(db),'search','saffron turbine',*opts]),contextlib.redirect_stdout(out):
            assert cli.main()==0
        return json.loads(out.getvalue())
    def dated(*opts,fail=False):
        p=subprocess.run([ROOT/'cortex-bin','--db',db,'search','saffron turbine',*opts],env=dict(HOME=tmp,PATH='',CORTEX_BLOOD_TRACE='stderr'),text=True,capture_output=True,timeout=10)
        if fail:
            assert p.returncode==2 and not p.stdout and not p.stderr
            return
        assert p.returncode==0,(opts,p.stderr)
        rows=json.loads(p.stdout)
        audit=json.loads(p.stderr)
        assert audit['surface']=='cli' and len(audit['candidates'])==len(rows)
        assert not any(s in p.stderr for s in [old,new,'turbine','rotor'])
        return rows
    for when,uid in [('2012-01-01',old),('2017-12-31T23:59:59+00:00',old),('2018-01-01',new)]:
        oracle=public('--historical','--as-of',when)
        rows=dated('--historical','--as-of='+when)
        assert [x['id'] for x in rows]==[uid]==[oracle[0]['id']],(when,rows)
        assert len(oracle)==2
        assert rows[0]['content']==oracle[0]['content']
    for local,utc,uid in [('2018-01-01T00:59:59+01:00','2017-12-31T23:59:59Z',old),
                          ('2017-12-31T19:00:00-05:00','2018-01-01T00:00:00Z',new),
                          ('2018-01-01T05:30:00.000+05:30','2018-01-01T00:00:00Z',new)]:
        oracle=public('--as-of',local)
        current=dated('--as-of',local)
        assert [x['id'] for x in current]==[uid]==[oracle[0]['id']],(local,oracle[0]['id'],uid)
        assert [x['id'] for x in dated('--as-of',utc)]==[uid]
    # Compare the same instant in UTC and a non-integral hour offset.
    with c:
        c.execute("UPDATE memories SET valid_from='2018-01-01T05:30:00.000001+05:30', valid_to='2018-01-01T00:00:00.999999Z' WHERE id=?", (new,))
    for stamp,expected in [('00.000000',[]),('00.000001',[new]),('00.999999',[new]),('01.000000',[])]:
        for clock,zone in [('00:00','Z'),('05:30','+05:30')]:
            when=f'2018-01-01T{clock}:{stamp}{zone}'
            assert [x['id'] for x in dated('--as-of',when)] == expected, when
            if expected:
                assert public('--as-of',when)[0]['id']==new
    with c:
        c.execute("UPDATE memories SET valid_from='2018-01-01', valid_to=NULL WHERE id=?", (new,))
    assert not dated('--as-of','2011-01-01')
    for invalid in ['2017-02-29','2018-01-01T00:00:00.0000001Z','bogus','2017-01-01T25:00:00Z','2017-02-29T12:00:00-02:00','2017-01-01T24:00:00Z','2018-02-01T10:00:00+15:00','2018-02-01T10:00:00+01:60']:
        dated('--as-of',invalid,fail=True)
    dated('--historical',fail=True)
    with c:c.execute("UPDATE memories SET scope_json=? WHERE id=?",(json.dumps({'channel':'amber'}),old))
    assert not dated('--as-of','2017-01-01')
    with c:c.execute("UPDATE memories SET scope_json='{}' WHERE id=?",(old,))
    with c:c.execute('UPDATE memory_recall_memberships SET revoked_at=created_at WHERE memory_id=?',(old,))
    assert not dated('--as-of','2017-01-01')
    with c:c.execute('UPDATE memory_recall_memberships SET revoked_at=NULL WHERE memory_id=?',(old,))
    def check(query, expected):
        plan = cognition.plan_recall(query)
        retriever = _cortex_modules()[1](store,semantic_weight=0.0,semantic_model_id=None)
        hits = retriever.search(query,temporal_mode=plan.temporal_mode,as_of=plan.as_of,graph_depth=0,
            threshold=plan.threshold,limit=plan.limit,token_budget=plan.token_budget)
        assert hits and hits[0].memory['id']==expected,(query,[x.memory['id'] for x in hits])
        out = json.loads(subprocess.check_output([ROOT/'cortex-bin','--planned-rank',db,query],
            env={'HOME':tmp,'PATH':''},timeout=8))
        assert out['plan']['as_of']==plan.as_of
        assert out['rows'][0]['id']==expected,out
        for row in out['rows']:
            assert row['status']==dispute.status(store,row['id']),row
        return out['rows']
    check('saffron turbine',new)
    check('saffron turbine in 2017',old)
    check('saffron turbine in 2018',new)
    def summary():
        import os
        from reader import read
        before=c.serialize()
        result,=read(db,'dispute-summary')
        assert c.serialize()==before
        oracle=dispute.report(store)
        assert result=={k:oracle[k] for k in ('open','memories')}
        env=dict(HOME=tmp,HERMES_HOME=tmp,CORTEX_HOME=tmp,CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0',PATH='')
        out=subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/dispute.py','--db',db],env=env,text=True,timeout=8)
        assert out.splitlines()[0]==f"open disputes: {result['open']} ({result['memories']} memories)"
    summary()
    assert dispute.mark(store,new,old,reason='synthetic disagreement')
    summary()
    assert check('saffron turbine',new)[0]['status']=='disputed'
    assert check('saffron turbine in 2017',old)[0]['status']=='disputed'
    assert dispute.resolve(store,new,old)
    summary()
    check('saffron turbine',new)
    c.execute("DELETE FROM edges WHERE relation='supersedes'")
    c.execute('UPDATE memories SET valid_to=NULL WHERE id=?',(old,))
    c.commit()
    rows = check('saffron turbine',new)
    assert rows[1]['id']==old and rows[1]['score']<rows[0]['score']
    from _cortex_bench_src import validity
    assert validity.superseded_ids(store)=={old}
    assert [x['id'] for x in dated()]==[new]  # direct surfaces withhold superseded rows
    oracle=public()
    assert oracle[1]['id']==old and oracle[1]['components']['superseded']==1
    after=rows[1]['score']
    with c:c.execute('update memories set supersedes_id=NULL where id=?',(new,))
    assert not validity.superseded_ids(store)
    unpenalized=json.loads(subprocess.check_output([ROOT/'cortex-bin','--planned-rank',db,'saffron turbine'],env={'HOME':tmp,'PATH':''},timeout=8))
    before=next(row['score'] for row in unpenalized['rows'] if row['id']==old)
    assert abs(after-before*validity.SUPERSEDED_FACTOR)<1e-5,(after,before)
    store.close()
    print('planned current, dated boundary, dispute precedence, resolution and undated demotion matched')
