"""Opt-in numeric JSONL, no query/body/IDs or changes to stdout."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, _cortex_modules

with tempfile.TemporaryDirectory() as home:
    db=Path(home)/'fixture.db'
    store=isolate(home)(db)
    db.chmod(0o600)
    env=dict(PATH='',HOME=home,CORTEX_BLOOD_DB=str(db))
    ids=[store.add_memory('The cedar workshop uses a '+noun+'.',source_type='benchmark',
         source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')[0]
         for noun in ('violet lantern','ceramic roof','bronze hinge')]
    engine=_cortex_modules()[1](store,semantic_weight=0,semantic_model_id=None)
    engine.density_budget_enabled=False
    q='cedar workshop'
    seen=set()
    def run(*args,stdin='',surfaces):
        p=subprocess.run([ROOT/'cortex-bin',*args],input=stdin,env=dict(env,CORTEX_BLOOD_TRACE='stderr'),capture_output=True,text=True,timeout=10)
        assert not p.returncode,(args,p.stderr)
        traces=list(map(json.loads,p.stderr.splitlines()))
        assert [t['surface'] for t in traces]==surfaces,(args,traces)
        assert not any(s in p.stderr for s in ids+['cedar','violet','bronze',home])
        for t in traces:
            assert t['trace_id'] not in seen and len(bytes.fromhex(t['trace_id']))==16
            seen.add(t['trace_id'])
            assert [x['slot'] for x in t['candidates']]==list(range(len(t['candidates'])))
            for x in t['candidates']:
                assert x['reason'] and isinstance(x['score'],(float,int))
                assert x['components'] and all(isinstance(v,(int,float)) for v in x['components'].values())
                if 'rank' not in x:continue
                assert (x['decision']=='selected')==(x['rank'] is not None)
        return list(map(json.loads,p.stdout.splitlines())),traces
    rows,t=run('--db',db,'search',q,'--limit','1',surfaces=['cli'])
    expected=engine.search(q,limit=1,token_budget=900,graph_depth=1)
    assert rows[0][0]['id']==expected[0].memory['id']
    assert len(t[0]['candidates'])==3
    selected,=[x for x in t[0]['candidates'] if x['decision']=='selected']
    for key in ['lexical','phrase','semantic','graph']:
        assert abs(selected['components'][key]-expected[0].components[key])<1e-6
    assert selected['rendered']
    assert abs(selected['score']-expected[0].score)<1e-5
    def decisions(trace,limit,budget,depth,oracle=None):
        if oracle is None: _,oracle=engine.search_detailed(q,limit=limit,token_budget=budget,graph_depth=depth)
        def signature(x):
            return (x['reason'],round(x['score'],5),*[round(x['components'][k],5) for k in ('lexical','phrase','graph','semantic')])
        assert sorted(map(signature,trace['candidates']))==sorted(map(signature,oracle.candidate_decisions)), (list(map(signature,trace['candidates'])), list(map(signature,oracle.candidate_decisions)))
    assert sum(x['decision']=='rejected' for x in t[0]['candidates'])==2
    decisions(t[0],1,700,1)
    for probe in ['cedar workshop, not violet','CEDAR WORKSHOP','cedar turbines generators quartz limestone granite corundum bauxite']:
        for mode,argv,depth in [('cli',('--db',db,'search',probe),1),('rank',('--read-db',db,'rank',probe,'6','700'),0)]:
            _,actual=run(*argv,surfaces=[mode])
            _,oracle=engine.search_detailed(probe,limit=6,token_budget=700,graph_depth=depth)
            assert oracle.candidate_decisions
            if 'not violet' in probe: assert sum(row['reason']=='score below the active retrieval threshold' for row in oracle.candidate_decisions)==1
            if 'turbines' in probe: assert all('insufficient direct relevance' in row['reason'] for row in oracle.candidate_decisions)
            decisions(actual[0],6,700,depth,oracle)
    _,small=run('--read-db',db,'rank',q,'6','31',surfaces=['rank'])
    decisions(small[0],6,31,0)
    for opts,name in [(('--provider','cortex',db,q),'provider'),(('--planned-rank',db,q),'planned'),
                      (('--read-db',db,'rank-context',json.dumps(dict(query=q,systems=[],versions=[],as_of=''))),'context')]:
        _,trace=run(*opts,surfaces=[name])
        decisions(trace[0],6,700,0)
        assert sum(x['decision']=='selected' for x in trace[0]['candidates'])==len(engine.search(q,limit=6,graph_depth=0))
    def packet(method,**params):return json.dumps(dict(jsonrpc='2.0',method=method,id=1,params=params))+'\n'
    init=packet('initialize')
    search=packet('tools/call',name='memory_search',arguments=dict(query=q))
    brief=packet('tools/call',name='context_brief',arguments=dict(task=q))
    for args,lines,names in [((),init+search+brief,['mcp','brief']),(('--provider','cortex',db),init+search,['provider'])]:
        result,traces=run('--mcp',*args,stdin=lines,surfaces=names)
        assert all(not r['result']['isError'] for r in result[1:])
        for decision in traces:decisions(decision,6,900,0 if args else 1)
        assert all(t['candidates'] for t in traces)
    _,empty=run('--provider','cortex',db,'hello',surfaces=['provider'])
    assert empty[0]['candidates']==[]
    _,core=run('--mcp',stdin=init+packet('tools/call',name='context_brief',arguments={}),surfaces=['brief'])
    assert len(core[0]['core'])==3 and all(x['decision']=='selected' for x in core[0]['core'])
    _,stream=run('--rank-lines',db,stdin=q+'\nabsentquartz\n',surfaces=['rank','rank'])
    decisions(stream[0],10,1000000,0)
    assert not stream[1]['candidates']
    _,lex=run('--db',db,'recall',q,'--json',surfaces=['lexical'])
    assert len(lex[0]['candidates'])==3
    _,limited=run('--db',db,'recall',q,'--json','--limit','1',surfaces=['lexical'])
    assert [x['decision'] for x in limited[0]['candidates']]==['selected','limit','limit']
    events='remember\tdemo\ta\tThe cedar workshop uses a violet lantern.\n'
    p=subprocess.run([ROOT/'cortex-bin'],env=dict(env,CORTEX_BLOOD_TRACE='stderr'),capture_output=True,text=True,
        input=events+'recall\tdemo\t-\tcedar\nsearch\tdemo\t-\tcedar\n',timeout=10)
    assert not p.returncode and 'cedar' not in p.stderr and 'violet' not in p.stderr
    assert [json.loads(x)['surface'] for x in p.stderr.splitlines()]==['event_recall','event_search']
    for audit in map(json.loads,p.stderr.splitlines()):
        assert len(bytes.fromhex(audit['trace_id']))==16 and audit['trace_id'] not in seen
        seen.add(audit['trace_id'])
        assert audit['candidates'] and all(row['reason'] and isinstance(row['score'],(int,float)) for row in audit['candidates'])
    env.update(CORTEX_BLOOD_WRITES='yes',CORTEX_BLOOD_SESSION='test',CORTEX_BLOOD_CHANNEL='blue')
    # Selection itself records experience; freeze the oracle before that write.
    _,prior=engine.search_detailed(q,limit=6,token_budget=120,graph_depth=1)
    payload,hist=run('--batch',db,'begin',q,'120',surfaces=['batch'])
    assert sum(x['rendered'] for x in hist[0]['candidates'])==len(payload[0]['rendered'])
    decisions(hist[0],6,120,1,prior)
    assert payload[0]['dropped']
    assert len(hist[0]['candidates'])==3
    print('redacted selections, limits, provider controls and MCP traces:',len(seen))
