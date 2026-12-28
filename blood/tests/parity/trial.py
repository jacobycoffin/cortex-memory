"""P-COG-04: a request never makes enforcement sticky."""
import json, tempfile
from reader import isolate, Path, _cortex_modules
from refusal import invoke

with tempfile.TemporaryDirectory() as home:
    Store=isolate(home)
    from _cortex_bench_src import metacognition, cognition, task_class
    db=Path(home)/'trial.db'
    s=Store(db)
    db.chmod(0o600)
    c=s._conn
    uid=s.add_memory('The cedar workshop uses a violet lantern.',source_type='benchmark',
                     source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')[0]
    c.execute('update memories set confidence=0.1,trust=0.1,currentness_confidence=0.1,dirty=0,volatility=0,updated_at="2099-01-01T00:00:00+00:00" where id=?',(uid,))
    c.commit()
    retriever=_cortex_modules()[1](s,semantic_weight=0.0)
    retriever.density_budget_enabled=False
    q='cedar workshop'
    def native(query=q,trial=False):
        return json.loads(invoke('--trial-once' if trial else '--provider','cortex',db,query))
    tasks=['open the file','pull request','terminal','file file file','calendar','email',
           'systemd unit','my preference','spreadsheet','web search','inbox calendar','github-actions']
    for term in tasks:
        query=q+' '+term
        assert native(query)['task_type']==task_class.classify(query).task_type,term
    plan=cognition.plan_recall(q)
    hit,=retriever.search(q,limit=plan.limit,token_budget=plan.token_budget,graph_depth=0)
    prior=metacognition.assess_retrieval(hit)
    assert prior.decision=='abstain'
    for n,p in [(49,0.95),(50,0.2),(50,0.95),(8,prior.raw_probability)]:
        c.execute('delete from metacognitive_predictions')
        for i in range(n):
            c.execute("""insert into metacognitive_predictions(prediction_id,task_id,memory_id,task_type,
                recall_mode,source_category,raw_probability,calibrated_probability,decision,reason,outcome,created_at)
                values(?,?,?,'general','lean',?,?,?,'use','fixture','helpful','2022-01-01')""",
                (str(i),str(i),uid,prior.source_category,p,p))
        c.commit()
        learned=s.calibrate_metacognitive_probability(prior.raw_probability,task_type='general',source_category=prior.source_category)
        expected=metacognition.assess_retrieval(hit,calibration=learned).as_record()
        ready=s.metacognition_enforcement_gate()['ready']
        assert ready==(n==50 and p==0.95)
        before=native()
        assert before['shadow']==[expected],(before['shadow'],expected)
        assert not before['enforced'] and before['evidence']
        trial=native(trial=True)
        assert trial['enforced']==ready
        assert bool(trial['evidence'])==(not ready or expected['decision']!='abstain')
        after=native()
        assert after==before,{k:(after[k],v) for k,v in before.items() if after[k]!=v}
        audit,=c.execute("select * from metacognitive_predictions where outcome='pending'")
        assert audit['applied']==int(ready) and audit['monitor_mode']==('enforce' if ready else 'shadow')
        for key in ('decision','reason','calibration_samples','calibration_scope','memory_id','raw_probability','calibrated_probability'):
            assert audit[key]==expected[key],key
        assert json.loads(audit['features_json'])==expected['features']
    s.close()
    print('task classes',len(tasks),'learned assessment, gate, single-request audit, return to shadow passed')
