"""Drive matched operator commands against independent synthetic ledgers."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add
from unittest.mock import patch
import contextlib,io,sys

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src import cli
    from _cortex_bench_src.retrieval import SCORE_SIGNAL_WEIGHTS
    db=Path(tmp)/'test-native.db'
    oracle=Path(tmp)/'test-reference.db'
    store=Store(oracle)
    a,b=[add(store,x) for x in ['The cedar lantern is violet.','The cedar lamp uses a glass lens.']]
    c=store._conn
    for kind in ('schema_formation','adaptive_reconsolidation'):
        c.execute(f"insert into {kind}_runs(run_id,status,model,started_at) values('run','completed','test','2025-01-01')")
    c.execute("""insert into adaptive_reconsolidation_proposals(proposal_id,run_id,task_id,memory_id,evidence_memory_id,memory_hash,evidence_hash,action,confidence,reason,status,created_at)
        values('rec','run','task',?,?,'m','e','extend',.8,'test','proposed','2025-01-01')""",(a,b))
    c.execute("""insert into schema_formation_proposals(proposal_id,run_id,cluster_signature,action,source_ids_json,included_source_ids_json,source_hashes_json,confidence,reason,status,created_at)
        values('sch','run','group','abstract','[]','[]','{}',.8,'test','proposed','2025-01-01')""")
    for uid in ('accept','reject','stale','monitor','bad'):
        weights=dict(SCORE_SIGNAL_WEIGHTS,lexical=.27 if uid!='bad' else .31)
        c.execute("""insert into scoring_weight_proposals(proposal_id,task_type,baseline_version,baseline_weights_json,proposed_weights_json,confidence,reason,max_deviation,explicit_confirmation_required,baseline_precision,status,created_at)
            values(?,'general','v1',?,?,.9,'test',.07,1,.8,'proposed','2025-01-01')""",(uid,json.dumps(SCORE_SIGNAL_WEIGHTS),json.dumps(weights)))
    proc=add(store,'Check the lens before lighting the lamp.')
    c.execute("update memories set kind='procedure' where id=?",(proc,))
    for i,(usage,label) in enumerate([('helpful','validated'),('pending','corrected'),('harmful','validated'),('validated',None),(None,'validated')]):
        moment=f'2026-01-0{i+1}T01:02:03.123456Z'
        if usage: c.execute('insert into usage_records(usage_id,task_id,memory_id,used,outcome,created_at) values(?,?,?,1,?,?)',(str(i),str(i),proc,usage,moment))
        if label: c.execute("insert into task_outcome_labels(label_id,task_id,outcome,actor,created_at) values(?,?,?,'test',?)",(str(i),str(i),label,moment))
    c.execute("update memories set approval_state='operator_approved' where id in (?,?)",(a,b))
    for key,action in [('keep','keep_separate'),('bad','merge'),('merge','merge'),('stale','merge')]:
        c.execute("insert into semantic_consolidation_runs(run_id,mode,status,model,started_at) values(?,'shadow','completed','demo','2025-01-01')",(key,))
        c.execute("""insert into semantic_consolidation_decisions(decision_id,run_id,left_id,right_id,left_hash,right_hash,action,confidence,reason,merged_content,status,created_at)
            select ?,?,l.id,r.id,case when ?='stale' then 'old' else l.content_hash end,r.content_hash,?,.65,'same device','The violet cedar lantern has a glass lens.','proposed','2025-01-01'
            from memories l,memories r where l.id=? and r.id=?""",(key,key,key,action,a,b))
    c.commit()
    native=Store(db);db.chmod(0o600);c.backup(native._conn)
    store.close()
    n=native._conn
    import sqlite3
    ref=sqlite3.connect(oracle)
    def call(*args,fail=False):
        p=subprocess.run([ROOT/'cortex-bin','--db',db,*args],env={'PATH':'','HOME':tmp},capture_output=True,text=True,timeout=8)
        if fail:
            assert p.returncode==2 and not p.stdout,args
            return
        stream=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory','--db',str(oracle),*args]),contextlib.redirect_stdout(stream):
            assert cli.main()==0
        assert p.returncode==0,(args,p.stderr)
        want=json.loads(stream.getvalue());got=json.loads(p.stdout)
        for obj,conn in ((want,ref),(got,n)):
            if 'schema_memory_id' in obj:
                assert conn.execute("select kind from memories where id=?",(obj.pop('schema_memory_id'),)).fetchone()[0]=='schema'
            if 'result_memory_id' in obj:
                uid=obj.pop('result_memory_id')
                assert conn.execute('select content from memories where id=?',(uid,)).fetchone()[0]=='The violet cedar lantern has a glass lens.'
        for key in ('history_id','restored_history_id'):
            if key in want:
                for conn,obj in ((n,got),(ref,want)):
                    assert conn.execute('select 1 from scoring_weight_history where history_id=?',(obj.pop(key),)).fetchone()
        if args[0]=='weight-proposals':
            for conn,obj in ((n,got),(ref,want)):
                for event in obj['auto_reverted']:
                    assert conn.execute("select 1 from scoring_weight_history where history_id=? and status='active'",(event.pop('restored_history_id'),)).fetchone()
        assert want==got,(args,want,got)
    def compare(sql):
        assert [tuple(row) for row in n.execute(sql)]==ref.execute(sql).fetchall(),sql
    snapshot=n.serialize()
    for malformed in [('reset-weights','--note=absent'),('reject-weight-proposal','--note','reject'),
                      ('rollback-weights','--reason=absent'),('schema-feedback','--reason=sch','correct'),
                      ('apply-weight-proposal','--confirm-large-change','--note=accept'),
                      ('reject-weight-proposal','--note','password='+'x'*32,'reject','--note=last')]:
        call(*malformed,fail=True)
        assert n.serialize()==snapshot
    for cmd,uid,table in [('schema-feedback','sch','schema_formation_proposals'),('reconsolidation-feedback','rec','adaptive_reconsolidation_proposals')]:
        for label in ('correct','wrong'):
            call(cmd,'--reason=first',uid,'--reason','test   label',label)
            compare(f'select status,feedback_label,feedback_reason,feedback_at is not null from {table}')
        n.execute(f"update {table} set status='applied'");n.commit()
        call(cmd,uid,'wrong',fail=True)
        assert n.execute(f'select status from {table}').fetchone()[0]=='applied'
    call('reject-weight-proposal','--note=not needed','reject')
    call('reject-weight-proposal','reject',fail=True)
    confirm='--confirm-large-change'
    call('apply-weight-proposal','bad',confirm,fail=True)
    call('apply-weight-proposal','accept',fail=True)
    call('apply-weight-proposal',confirm,'--note=first','accept',confirm,'--note','trial')
    call('apply-weight-proposal','stale',confirm,fail=True)
    call('rollback-weights','--reason','restore baseline','accept')
    call('reset-weights','--note=explicit reset','general')
    compare('select proposal_id,status,decided_by,decision_note,rollback_reason from scoring_weight_proposals order by proposal_id')
    compare('select task_type,policy_version,status,actor,note from scoring_weight_history order by rowid')
    for conn in (ref,n):
        assert [json.loads(x[0]) for x in conn.execute('select weights_json from scoring_weight_history order by rowid')]==[dict(SCORE_SIGNAL_WEIGHTS,lexical=.27),SCORE_SIGNAL_WEIGHTS,SCORE_SIGNAL_WEIGHTS]
    call('apply-weight-proposal','monitor',confirm)
    for i in range(10):
        n.execute("""insert into memory_traces(trace_id,task_id,goal,context_summary,task_type,recall_mode,retrieval_reason,candidate_memories_json,influence_json,created_at,updated_at)
            values(?,?,'test','fixture','general','default','test',?,?,'2099-01-01','2099-01-01')""",
            (str(i),str(i),json.dumps([dict(memory_id=a,selected=True)]),json.dumps([dict(memory_id=a,influenced=i<4)])))
    n.commit()
    # Match generated IDs and clocks for the pre-reversion snapshot only.
    n.execute("create trigger halt before insert on scoring_weight_history begin select raise(abort,'stop');end")
    n.commit()
    call('weight-proposals',fail=True)
    assert n.execute("select status from scoring_weight_history where proposal_id='monitor'").fetchone()[0]=='active'
    n.execute('drop trigger halt');n.commit()
    n.backup(ref)
    call('weight-proposals')
    compare('select proposal_id,status,rollback_reason from scoring_weight_proposals order by proposal_id')
    assert n.execute("select status from scoring_weight_proposals where proposal_id='monitor'").fetchone()[0]=='auto_reverted'
    n.backup(ref)
    call('weight-proposals')
    for conn in (ref,n):
        conn.execute("update memories set approval_state='operator_approved' where id=?",(proc,))
        hashes=dict(conn.execute('select id,content_hash from memories'))
        conn.execute("""insert into adaptive_reconsolidation_proposals(proposal_id,run_id,task_id,memory_id,evidence_memory_id,memory_hash,evidence_hash,action,confidence,reason,status,created_at)
            values('more','run','extend',?,?,?,?,'extend',.8,'test','proposed','2025-01-01')""",(a,b,hashes[a],hashes[b]))
        conn.execute("""insert into schema_formation_proposals(proposal_id,run_id,cluster_signature,action,abstract_content,source_ids_json,included_source_ids_json,source_hashes_json,confidence,reason,status,created_at)
            values('abstract','run','lamps','abstract','Lamps use lenses to focus light.',?,?,?,.8,'examples','proposed','2025-01-01')""",(json.dumps(list(hashes)),json.dumps(list(hashes)),json.dumps(hashes)))
        conn.commit()
    for field in ('pinned','protected'):
        with n:n.execute(f'update memories set {field}=1 where id=?',(a,))
        snapshot=n.serialize()
        call('apply-reconsolidation','--confirm-protected','more',fail=True)
        assert n.serialize()==snapshot
        with n:n.execute(f'update memories set {field}=0 where id=?',(a,))
    with n:n.execute("update adaptive_reconsolidation_proposals set protected_confirmation_required=1 where proposal_id='more'")
    snapshot=n.serialize()
    call('apply-reconsolidation','more','--confirm-protected',fail=True)
    assert n.serialize()==snapshot
    with n:n.execute("update adaptive_reconsolidation_proposals set protected_confirmation_required=0 where proposal_id='more'")
    call('apply-reconsolidation','--confirm-protected','more')
    def witnesses():
        return list(map(tuple,n.execute("select weight,evidence_count,evidence_key from edges join edge_evidence using(src_id,dst_id,relation) where relation='extends'")))
    once = witnesses()
    assert len(once) == 1 and once[0][-1] == 'more'
    with patch.object(sys,'argv',['cortex-memory','--db',str(oracle),'apply-reconsolidation','more']):
        try:
            cli.main()
        except ValueError as exc:
            assert 'not proposed' in str(exc)
        else:
            raise AssertionError('oracle accepted a repeated proposal')
    call('apply-reconsolidation','more',fail=True)
    assert witnesses() == once
    compare('select src_id,dst_id,relation,weight from edges')
    n.execute("update edges set evidence_count=2 where relation='extends'");n.commit()
    call('undo-reconsolidation','more',fail=True)
    assert n.execute("select count(*) from edge_evidence where relation='extends'").fetchone()[0]==1
    n.execute("update edges set evidence_count=1 where relation='extends'");n.commit()
    call('undo-reconsolidation','more');call('undo-reconsolidation','more')
    compare('select src_id,dst_id,relation,weight from edges')
    n.execute("create trigger block_example before insert on edge_evidence when new.relation='example_of' begin select raise(abort,'stop');end")
    n.commit();call('apply-schema','abstract',fail=True)
    assert not n.execute("select id from memories where kind='schema'").fetchone()
    n.execute('drop trigger block_example');n.commit()
    call('apply-schema','abstract')
    compare('select relation,count(*) from edges group by relation')
    assert n.execute('select count(*) from edges').fetchone()[0]==6
    call('undo-schema','abstract');call('undo-schema','abstract')
    compare('select relation,active,count(*) from memory_dependencies group by relation,active')
    compare('select content,kind,state from memories order by content')
    call('semantic-consolidation-feedback','--reason=first','bad','wrong','--reason','different models')
    compare('select label,reason,actor from semantic_consolidation_feedback')
    apply='apply-semantic-consolidation'
    call(apply,'stale');call(apply,'keep')
    n.execute("create trigger stop_link before insert on edge_evidence begin select raise(abort,'stop');end")
    n.commit();call(apply,'merge',fail=True)
    compare('select content,state from memories order by content')
    n.execute('drop trigger stop_link');n.commit()
    call(apply,'merge');call(apply,'merge',fail=True)
    for sql in ['select content,state,kind,approval_state,source_type from memories order by content',
                'select evidence_id,relation from memory_dependencies order by evidence_id',
                'select dst_id,relation,weight from edges order by dst_id',
                'select run_id,judgment_count,merge_count,keep_count,applied_count from semantic_consolidation_runs order by run_id']:
        compare(sql)
    assert n.execute("select count(*) from memories where source_type='semantic_consolidation' and state='active'").fetchone()[0]==1
    assert n.execute("select count(*) from edge_evidence where relation='consolidates'").fetchone()[0]==2
    assert not n.execute('pragma foreign_key_check').fetchall()
    call('undo-semantic-consolidation','merge')
    compare('select content,state from memories order by content')
    compare('select decision_id,status from semantic_consolidation_decisions order by decision_id')
    call('procedures-sync')
    assert not n.execute("select 1 from sqlite_master where name='procedure_outcomes'").fetchone()
    for _ in range(2):
        call('procedures-sync','--apply')
        compare('select * from procedure_outcomes order by at')
    assert n.execute('select count(*) from procedure_outcomes').fetchone()[0]==3
    for conn in (ref,n):
        conn.execute("update memories set updated_at='2000-01-01T00:00:00+00:00',importance=.15,confidence=.3 where id in (?,?)",(a,b))
        conn.commit()
    call('maintenance')
    n.execute("create trigger block_log before insert on maintenance_log begin select raise(abort,'stop');end");n.commit()
    call('maintenance','--apply',fail=True)
    compare('select content,state from memories order by content')
    n.execute('drop trigger block_log');n.commit()
    call('maintenance','--apply')
    assert n.execute("select count(*) from memories where state='cold'").fetchone()[0]==2
    compare('select content,state from memories order by content')
    compare('select action,dry_run from maintenance_log')
    ref.close();native.close()
    print('paired feedback, rejection, confirmation, stale baseline, rollback and reset passed')
