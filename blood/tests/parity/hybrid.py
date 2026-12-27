"""Independent tagged paths against Python's real candidate generators."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as tmp:
    db = Path(tmp)/'union.db'
    store = isolate(tmp)(db)
    db.chmod(0o600)
    c = store._conn
    def add(text):
        return store.add_memory(text,source_type='benchmark',source_category='TOOL_VERIFIED',
            approval_state='operator_approved',storage_policy='explicit')[0]
    lex = add('Orchid grows in a greenhouse.')
    feat = add('The violet server runs SQLite.')
    named = add('A cobalt rotor turns slowly.')
    with c:
        # Isolate one path for ablation; no fabricated Python search responses.
        c.execute('DELETE FROM memory_features WHERE memory_id IN (?,?)',(lex,named))
        nid = store._ensure_neighborhood_tx(c,slug='service-orchid',label='Orchid',category='service')
        c.execute("INSERT INTO memory_neighborhood_memberships(memory_id,neighborhood_id,confidence,origin,explanation,created_at) VALUES(?,?,0.94,'deterministic','fixture',datetime('now'))",(named,nid))
    q = 'orchid computer'
    paths = dict(lexical=store.fts_search(q),feature=store.feature_search(q),named=store.neighborhood_search(q))
    expected = {k:{row['id'] for row in v} for k,v in paths.items()}
    assert expected==dict(lexical={lex},feature={feat},named={named}),expected
    from _cortex_bench_src.latency_budget import budget_from
    traces = set()
    with subprocess.Popen([ROOT/'cortex-bin','--hybrid-lines',db],env={'HOME':tmp,'PATH':'','CORTEX_BLOOD_TRACE':'stderr'},stderr=subprocess.PIPE,
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as p:
        def ask(omit='',deadline=0,limit=10):
            reference=budget_from(deadline/1000)
            print(json.dumps(dict(query=q,omit=omit,deadline_us=deadline,clock='2030-01-01',limit=limit)),file=p.stdin,flush=True)
            out = json.loads(p.stdout.readline())
            trace = out['trace']
            assert trace['cold']==(not traces)
            assert sum(trace['stage_us'])==trace['total_us']>0
            assert isinstance(trace['id'],str) and len(trace['id'])==32 and trace['id'] not in traces
            audit=json.loads(p.stderr.readline())
            assert audit['trace_id']==trace['id'] and audit['surface']=='hybrid'
            assert all(x not in json.dumps(audit).lower() for x in (lex,feat,named,'orchid','computer','cobalt','violet'))
            for a,b in zip(audit['candidates'],trace['candidates'],strict=True):
                assert a['score']==b['score'] and isinstance(a['score'],(float,int))
                assert a['reason']==b['reason'] and a['reason']
            traces.add(str(trace['id']))
            assert all(x not in json.dumps(trace).lower() for x in (lex,feat,named,'orchid','computer','cobalt','violet'))
            assert out['timed_out']==reference.expired()==(0<deadline<=trace['total_us'])
            return out
        first = ask()
        assert first['rows']==ask()['rows']==ask(deadline=30_000_000)['rows']
        assert {x['id'] for x in first['rows']}=={lex,feat,named},first
        for key in paths:
            actual = ask(key)['rows']
            assert actual==[x for x in first['rows'] if x['id'] not in expected[key]],(key,actual)
        tight = ask(limit=1)['trace']['candidates']
        assert sorted(x['decision'] for x in tight)==['budget_or_diversity']*2+['selected']
        assert [x['id'] for x in ask(deadline=1)['rows']]==[lex]
        with c:
            c.execute("UPDATE memory_recall_memberships SET revoked_at=datetime('now') WHERE memory_id=?",(named,))
        assert {x['id'] for x in ask()['rows']}=={lex,feat}
        p.stdin.close()
        assert p.wait(timeout=4)==0
    store.close()
    print('Python lexical, feature, named pools; ablations, replay, timeout, redaction, timing, revocation passed')
