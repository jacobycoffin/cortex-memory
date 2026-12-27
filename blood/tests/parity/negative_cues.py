"""Suppression is a ranking change, never an archive or another write."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, _cortex_modules

with tempfile.TemporaryDirectory() as home:
    db=Path(home)/'test.db'
    s=isolate(home)(db);db.chmod(0o600)
    from _cortex_bench_src import negative_cues
    bodies=['The maintenance window moves to Monday.', 'The maintenance window begins Saturday.',
            'Truck maintenance occurs on Friday.', 'Trucking maintenance is on Tuesday.',
            'The old switch maintenance requires a red toolbox.', 'The old router maintenance requires a green wrench.']
    ids=[s.add_memory(b,source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')[0] for b in bodies]
    engine=_cortex_modules()[1](s,semantic_weight=0,semantic_model_id=None)
    engine.density_budget_enabled=False
    c=s._conn
    version=c.execute('pragma data_version').fetchone()[0]
    for suffix in ['not Monday','other than Monday','except for the Monday','besides Monday','instead of Monday','anything but Monday','without Monday','excluding Monday',"don't mention Monday",'not the truck one','not the old switch','not Monday, not Saturday','notation']:
        q='maintenance, '+suffix
        expected,diagnostics=engine.search_detailed(q,limit=6,token_budget=700,graph_depth=1)
        p=subprocess.run([ROOT/'cortex-bin','--db',db,'search',q],env=dict(HOME=home,PATH='',CORTEX_BLOOD_TRACE='stderr'),text=True,capture_output=True,check=True,timeout=10)
        got=json.loads(p.stdout)
        assert [x['id'] for x in got]==[x.memory['id'] for x in expected],(suffix,[ids.index(x['id']) for x in got],[ids.index(x.memory['id']) for x in expected])
        audit=json.loads(p.stderr)
        demoted=[row for row in audit['candidates'] if row['components'].get('before',0)>0]
        assert len(demoted)==sum(bool(x['components'].get('negative_cue')) for x in diagnostics.candidate_decisions),(suffix,len(demoted),diagnostics.candidate_count)
        for item in demoted:
            assert abs(item['score']-item['components']['before']*negative_cues.PENALTY)<1e-6
    assert version==c.execute('pragma data_version').fetchone()[0]
    import os,sys
    env=dict(HOME=home,HERMES_HOME=home,CORTEX_HOME=home,PATH='',CORTEX_MODEL_DIR=home+'/missing',CORTEX_SEMANTIC_WEIGHT='0',CORTEX_LIVE_DISCOVERY='0')
    term='Monday';plain='maintenance window'
    ref=subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/check_negative_cues.py','--db',db,'--query',plain,'--term',term],env=env,text=True,timeout=10)
    lines=[]
    for title,query in [('plain',plain),('negated',f'{plain} (not the {term})')]:
        lines+=['',f'{title}: {query}']
        hits=json.loads(subprocess.check_output([ROOT/'cortex-bin','--db',db,'search',query,'--limit=5'],env=env,text=True,timeout=8))
        for hit in hits:
            content=hit['content'][:60].replace('\n',' ')
            mark='  <-- excluded term' if term.lower() in content.lower() else ''
            lines.append(f"  {hit['id'][:8]}  {hit['score']:.4f}  {content}{mark}")
    assert lines==ref.splitlines(),(lines,ref.splitlines())
    print('negative cues: whole words, multi-term, nine patterns, score and order matched')
