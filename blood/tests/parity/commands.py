"""Read-only operator commands against the pinned store, not the provider."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    path=Path(tmp)/'reports.db'
    s=Store(path);path.chmod(0o600)
    c=s._conn
    binary=ROOT/'cortex-bin'
    env=dict(HOME=tmp,PATH='')
    def check():
        def run(*args):
            out=subprocess.run([binary,'--db',path,*args],capture_output=True,text=True,env=env)
            assert out.returncode==0,(args,out.stderr)
            return json.loads(out.stdout)
        before=c.execute('pragma data_version').fetchone()[0]
        for cmd,func in [('audit',s.audit),('recall-set-health',s.recall_set_health),
                     ('pruning-report',s.adaptive_pruning_snapshot),('schema-proposals',s.schema_formation_snapshot),
                     ('reconsolidation-proposals',s.adaptive_reconsolidation_snapshot),
                     ('semantic-consolidation-report',s.semantic_consolidation_snapshot)]:
            expected=func();actual=run(cmd)
            assert actual==expected,(cmd,[k for k in expected if actual.get(k)!=expected[k]])
        for n in (1,100):
            assert run('write-decisions','--limit',str(n))==s.memory_write_decisions(limit=n)
            assert run('write-decisions','--summary','--limit',str(n))==s.memory_write_summary(limit=n)
            assert run('traces','--summary','--limit',str(n))==s.memory_trace_summary(limit=n)
            assert run('context-feedback','--limit',str(n))==s.context_feedback_summary(limit=n)
            for task in ('','synthetic-trace','missing'):
                assert run('traces','--limit',str(n),'--task-id',task)==s.memory_traces(limit=n,task_id=task)
        vault=run('vault-status')
        assert vault['sources']==list(s.document_manifest().values())
        assert vault['active_chunks']==sum(len(s.document_chunks(r['source_path'],active_only=True)) for r in vault['sources'])
        assert c.execute('pragma data_version').fetchone()[0]==before
    check()
    s.record_memory_trace_decision(task_id='synthetic-trace',session_id=None,goal='fixture',
        context_summary='catalog',task_type='general',recall_mode='default',retrieval_used=True,
        retrieval_reason='fixture',queries=['lantern'],candidate_memories=[])
    uid=add(s,'The observatory telescope uses a copper lens hood.')
    c.execute("insert into memory_context_outcomes values('synthetic-trace',?,'key','{}',1,1,'validated',datetime('now'))",(uid,))
    c.execute('update memory_traces set candidate_memories_json=?,evaluations_json=?,influence_json=?,selected_memory_ids_json=?',
        [json.dumps(x) for x in ([{'reason':'gate','components':{'context_gate':0.4}},{'selected':True,'memory_id':uid}],
          [{'rating':'Helpful'},{'rating':'Irrelevant'}],[{'influenced':True}],[uid])])
    c.execute("update memories set approval_state='operator_approved',importance=0.1,confidence=0.3,created_at='2001-01-01',updated_at='2001-01-01'")
    c.commit()
    subprocess.check_output([binary,'--lifecycle',path,'propose-cool',uid],env=env)
    subprocess.check_output([binary,'--write-db',path,'vault-note','Lamp.md','# Lamp\nThe violet lamp uses a glass chimney in the workshop.'],env=env)
    check()
    c.execute('delete from memory_fts where memory_id=?',(uid,));c.commit()
    assert not s.audit()['ok']
    check()
    s.close()
    print('CLI audit, health, vault, decisions, traces and four review snapshots matched empty/populated/damaged stores')
