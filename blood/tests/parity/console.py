"""Compare genuine argparse entry points, including output and return status."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add
import contextlib,io,sys,os,sqlite3
from unittest.mock import patch

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src import cli
    db=Path(tmp)/'cli.db'
    store=Store(db);db.chmod(0o600)
    count=0
    def check(*args,raw=True):
        global count
        argv=['--db',str(db),*args]
        stream=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory',*argv]),contextlib.redirect_stdout(stream):
            rc=cli.main()
        native=subprocess.run([ROOT/'cortex-bin',*argv],env={'HOME':tmp,'PATH':'','COLUMNS':os.getenv('COLUMNS','')},capture_output=True,text=True,timeout=8)
        assert native.returncode==rc,(args,rc,native.returncode)
        parse=(lambda text:text) if raw else json.loads
        if '--jsonl' in args: parse=lambda text:list(map(json.loads,text.splitlines()))
        want=parse(stream.getvalue());got=parse(native.stdout)
        if args[0]=='quality-report':
            from datetime import datetime
            for obj in (got,want):
                assert datetime.fromisoformat(obj.pop('generated_at')).tzinfo
                assert datetime.fromisoformat(obj['scoring'].pop('generated_at')).tzinfo
        if args[0]=='scoring-trend':
            from datetime import datetime
            for obj in (got,want): assert datetime.fromisoformat(obj.pop('generated_at')).tzinfo
        if got!=want:
            import difflib
            diff=difflib.unified_diff(json.dumps(want,sort_keys=True,indent=2).splitlines(),
                                      json.dumps(got,sort_keys=True,indent=2).splitlines())
            raise AssertionError((args,'\n'.join(diff)[:800]))
        count+=1
    def analytics():
        check('quality-report',raw=False)
        check('refinery-report',raw=False)
        check('scoring-trend',raw=False)
        check('scoring-trend','--weeks','1','--limit','8',raw=False)
        for name in ('learning-dataset','decision-log','attention-learning','neighborhood-report','context-feedback','scoring-trend'):
            check(name,'--limit=0',raw=False)
            check(name,'--limit','7','--limit=-2',raw=False)
        check('scoring-trend','--weeks=0','--limit=+2',raw=False)
        check('learning-dataset',raw=False)
        check('learning-dataset','--jsonl','--limit','7')
        for op in ('decision-log','attention-learning','neighborhood-report','refinery-summary'):
            check(op,raw=False)
            if op!='refinery-summary': check(op,'--limit','1',raw=False)
    analytics()
    check('panel');check('panel','--task-id','missing')
    check('status');check('why','absent');check('proposals');check('recall-stats',raw=False)
    uid=add(store,'The telescope lives in the west observatory.')
    check('status');check('why',uid[:8])
    for role in ('canonical','claim','event','reference'):
        store._conn.execute('update memories set record_role=? where id=?',(role,uid));store._conn.commit()
        check('refinery-shadow','telescope',raw=False)
    store._conn.execute("update memories set record_role='canonical' where id=?",(uid,));store._conn.commit()
    check('refinery-shadow','xylophonic',raw=False)
    c=store._conn
    store.log_access(uid,'retrieved')
    c.execute("insert into usage_records(usage_id,task_id,memory_id,outcome,created_at) values('u','t',?,'validated',datetime('now'))",(uid,))
    c.execute('create table if not exists procedure_outcomes(procedure_id text)')
    c.execute('insert into procedure_outcomes values(?)',(uid,))
    c.execute('create table if not exists recall_score_breakdown(memory_id text,rank integer,score real,components_json text,created_at text)')
    c.execute("insert into recall_score_breakdown values(?,2,0.72,?,datetime('now'))",(uid,json.dumps(dict(trust=.43,semantic_fusion=.12))))
    c.commit()
    check('status');check('why',uid)
    other=add(store,'A second telescope uses glass lenses.')
    assert store.add_edge(uid,other,'related',evidence_type='manual',explanation='fixture optics')
    store.record_memory_trace_decision(task_id='telescope-task',session_id=None,goal='fixture',
        context_summary='catalog',task_type='general',recall_mode='default',retrieval_used=True,
        retrieval_reason='fixture',queries=['telescope'],candidate_memories=[dict(memory_id=uid,selected=True)])
    c.execute("insert into sleep_runs(run_id,mode,status,cutoff_at,started_at) values('run','shadow','running','2020-01-01','2020-01-02')")
    c.execute("insert into sleep_proposals(proposal_id,run_id,kind,src_id,rationale,created_at) values('synthetic','run','context_review',?,'Review the source.',datetime('now'))",(uid,))
    for i in range(4):
        c.execute("insert into recall_runs(recall_id,mode,requested_limit,token_budget,estimated_tokens,prepare_ms,abstained,created_at) values(?,'default',6,1000,?,?,?,datetime('now'))",(str(i),100*i,i*i,i==0))
    c.commit()
    c.execute("insert into lifecycle_events(memory_id,from_state,to_state,created_at) values(?,'active','cold','2025-01-01')",(uid,))
    c.execute("insert into policy_events(event_id,event_type,actor,created_at) values('pol','promoted','','2025-01-01')")
    c.execute("insert into operator_review_decisions(review_id,item_type,item_key,src_id,action,reason_code,actor,created_at) values('rev','new_memory','a',?,'approve','good_source','tester','2025-01-01')",(uid,))
    c.execute("insert into scoring_weight_proposals(proposal_id,task_type,baseline_version,baseline_weights_json,proposed_weights_json,confidence,reason,max_deviation,status,created_at) values('prop','general','v1','{}','{}',.9,'test',0,'proposed','2025-01-01')")
    c.execute("update memories set source_category='AGENT_INFERENCE',source_context='' where id=?",(other,))
    c.execute("update memories set kind='episode' where id=?",(uid,))
    for i in range(12):
        selected=[dict(memory_id=uid,selected=True,components=dict(semantic=.7,shadow_score_delta=.1),estimated_tokens=24),
                  dict(memory_id=other,selected=True,components=dict(utility=.4,lexical=.8,live_weight_lexical=.13,shadow_score_delta=-.1),estimated_tokens=16)]
        influence=[dict(memory_id=uid,influenced=True),dict(memory_id=other,influenced=False)]
        ratings=[dict(memory_id=uid,rating='Helpful'),dict(memory_id=other,rating='Harmful')]
        c.execute("""insert into memory_traces(trace_id,task_id,goal,context_summary,task_type,recall_mode,retrieval_reason,candidate_memories_json,influence_json,evaluations_json,created_at,updated_at)
            values(?,?,'test','demo','general','default','test',?,?,?,?,?)""",(str(i),str(i),json.dumps(selected),json.dumps(influence),json.dumps(ratings),f'2025-01-{i+1:02}', '2025-01-15'))
    for i in range(36):
        c.execute("insert into memory_experience_events(event_id,event_type,memory_id,evidence_key,event_day,metadata_json,created_at) values(?,?,?,?,?,?,?)",
                  (str(i),'memory_used' if i%2 else 'memory_selected',uid,'lens-'+str(i),'2026-01-01',
                   '{"quality":3}' if i%3 else '[]',f'2026-01-01T00:00:{i:02}Z'))
    assert len(store.learning_experience_dataset()['split_counts'])==3
    c.commit()
    c.execute("update memories set approval_state='operator_approved' where id=?",(uid,))
    c.execute("""insert into memory_creation_proposals(proposal_id,proposal_key,candidate_hash,content,status,result_memory_id,first_seen_at,last_seen_at)
                 select 'lens','key','digest',content,'remembered',id,'2026-01-01','2026-01-02' from memories where id=?""",(uid,))
    c.execute("update memory_experience_events set proposal_id='lens' where event_id='35'")
    c.execute("update memory_experience_events set memory_id=NULL where event_id='34'")
    c.commit()
    check('learning-dataset','--include-text',raw=False)
    check('learning-dataset','--jsonl','--limit=3','--include-text')
    check('learning-dataset',raw=False)
    for column,value in [('scope_json',json.dumps({'channel':'amber'})),('state','archived'),
                         ('approval_state','unreviewed'),('content','sk-'+'proj-'+'a'*60)]:
        old=c.execute(f'select {column} from memories where id=?',(uid,)).fetchone()[0]
        c.execute(f'update memories set {column}=? where id=?',(value,uid));c.commit()
        for extra in ([],['--jsonl']):
            result=subprocess.run([ROOT/'cortex-bin','--db',db,'learning-dataset','--include-text',*extra],
                                  capture_output=True,env={'HOME':tmp,'PATH':''},timeout=8)
            assert result.returncode==2 and not result.stdout and not result.stderr
        c.execute(f'update memories set {column}=? where id=?',(old,uid));c.commit()
    for change in ("status='pending'", "content='unrelated'", "redacted=1", "result_memory_id=NULL"):
        c.execute("update memory_creation_proposals set "+change+" where proposal_id='lens'");c.commit()
        result=subprocess.run([ROOT/'cortex-bin','--db',db,'learning-dataset','--include-text','--jsonl'],
                              capture_output=True,env={'HOME':tmp,'PATH':''},timeout=8)
        assert result.returncode==2 and not result.stdout and not result.stderr
        c.execute("""update memory_creation_proposals set status='remembered',redacted=0,result_memory_id=?,
                     content=(select content from memories where id=?) where proposal_id='lens'""",(uid,uid));c.commit()
    c.execute("update memory_experience_events set memory_id=?,proposal_id=NULL where event_id in ('34','35')",(uid,))
    c.execute("delete from memory_creation_proposals where proposal_id='lens'")
    for i in range(54):
        c.execute("insert into attention_observations values(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (str(i),'general','bad' if i%3 else '["lens"]','short',100,'short',100+i,'demo',1,
                   ('pending','control','ignored','no_context')[i] if i<4 else 'used','pending',f'2026-01-{1+i%9:02}',None))
    for i,name in enumerate(['alpha','zeta']):
        c.execute("insert into attention_weights values('general',?,'short',3,1,2,0,?,?,'2025-01-01')",
                  (name,i-.75,'2099-01-01T00:00:00Z' if i else '2000-01-01T00:00:00Z'))
        state='admitted' if i else 'held'
        c.execute("insert into memory_neighborhood_evaluations values('project',?,?,?,2,?,'demo','2026-01-01')",(name,name,4+i,state))
        c.execute("insert into memory_neighborhood_decision_events values(?,'project',?,?,NULL,?,5,2,'demo',?)",(name,name,name,state,str(i)))
    assert c.execute("update memory_presentations set readability_flags_json=?,presentation_version='old' where memory_id=?",(json.dumps(['raw_output','extra']),uid)).rowcount==1
    c.commit()
    analytics()
    store.close()
    check('panel');check('panel','--width','40');check('panel','--task-id','telescope-task')
    check('proposals','list');check('proposals','--json',raw=False);check('proposals','--kind','other')
    check('recall-stats',raw=False)
    check('harness-contract',raw=False)
    check('harness-contract','--tool-name','memory_demo',raw=False)
    check('harness-contract','--tool-name=memory_demo',raw=False)
    check('harness-contract','--tool-name=first','--tool-name','second',raw=False)
    check('views','list')
    installed=subprocess.check_output([ROOT/'cortex-bin','--db',db,'views','install'],env={'PATH':''},text=True)
    assert installed=='installed 4 preset(s): new, pinned, unsure, cold\n'
    check('views','install');check('views','list');check('views','run','unknown')
    for preset in ('new','pinned','unsure','cold'):
        check('views','explain',preset);check('views','run',preset)
    check('explain',uid[:8],raw=False)
    check('explain','missing',raw=False)
    for cmd in ['stats','audit','review list','vault-status','traces','write-decisions --limit 1',
                'write-decisions --summary','traces --summary','context-feedback','pruning-report','schema-proposals','reconsolidation-proposals',
                'semantic-consolidation-report','recall-set-health']:
        check(*cmd.split(),raw=False)
    # Tied writes use descending rowid; events use sequence, not wall time.
    with sqlite3.connect(db) as conn:
        for i in range(5):
            conn.execute("""insert into memory_write_decisions(decision_id,candidate_hash,kind,context_mode,
                reusable_score,durability,independently_understandable,decision,reason,created_at)
                values(?,?,'semantic','standalone',0.5,'durable',1,?,'fixture','2099-01-01')""",
                (f'write-{i}',str(i),'create' if i%2 else 'ignore'))
            conn.execute("""insert into memory_trace_events(event_id,task_id,event_type,payload_json,created_at)
                values(?,?,'fixture','{}',?)""",(f'event-{i}',str(i%2),f'2025-01-0{5-i}'))
    for name in ('traces','write-decisions'):
        for opts in ((),('--summary',)):
            for flags in (('--limit=0',),('--limit','-2'),('--limit=+2',),('--limit','4','--limit=-1')):
                check(name,*opts,*flags,raw=False)
        for flags in (('--limit=-9223372036854775809',),('--limit','+'+'9'*80),
                      ('--limit=+0_2',),('--limit=-0_0',),('--limit','-1_2'),('--limit','  0_3  '),
                      ('--limit='+('0'*30)+'2',),('--limit='+('9'*80),'--limit','2')):
            check(name,*flags,raw=False)
            check(name,'--summary',*flags,raw=False)
            if name=='traces': check(name,'--jsonl',*flags,raw=False)
    for opts in ((),('--jsonl',),('--summary',),('--summary','--jsonl')):
        check('traces',*opts,'--task-id=0','--limit=-2',raw=False)
        check('traces','--limit=0',*opts,'--task-id','1','--limit=+2',raw=False)
    check('panel','--color','--task-id=1')
    with sqlite3.connect(db) as conn:
        conn.execute('create table recall_receipts(turn_id text primary key,cited_ids text)')
        conn.execute('insert into recall_receipts values(?,?)',('1',uid))
        conn.execute('update memory_traces set retrieval_reason=? where task_id=?',('violet lantern '*20,'1'))
    for columns in ('12','54','300','bad'):
        with patch.dict(os.environ,COLUMNS=columns):
            check('panel','--task-id','1','--width=0','--color')
            check('panel','--task-id=1','--limit','0')
    check('panel','--task-id=1','--width','31','--color','--limit=2')
    with sqlite3.connect(db) as conn:
        ids=[uid,other]
        for i in range(8):
            mid='extra-'+str(i)
            conn.execute("insert into memories(id,content,content_hash,created_at,updated_at,observed_at) select ?,content,content_hash,created_at,updated_at,observed_at from memories where id=?",(mid,uid))
            ids.append(mid)
        conn.execute("update memory_traces set selected_memory_ids_json=? where task_id=?",(json.dumps(ids),'1'))
    check('panel','--limit=10','--color','--task-id=1')
    check('panel','--limit=9','--task-id=1')
    for extra in [[],['--color']]:
        check('panel','--limit=-2','--task-id=1',*extra)
        check('panel','--width','-5','--task-id=1',*extra)
        check('panel','--width=+40','--limit=+9','--limit','-1','--task-id=1',*extra)
    # Legacy TEXT columns can contain invalid JSON or the wrong container.
    # Test the newest row only and mixed windows, without repairing the store.
    with sqlite3.connect(db) as conn:
        conn.execute("""update memory_write_decisions set quality_flags_json='broken',
            contradiction_ids_json='{}',decision='',durability=''
            where rowid=(select rowid from memory_write_decisions order by created_at desc,rowid desc limit 1)""")
        conn.execute("""update memory_traces set retrieval_context_json='[]',queries_json='null',
            candidate_memories_json='broken',influence_json='{}',evaluations_json='false',
            selected_memory_ids_json='42',rejected_memory_ids_json='[',memory_actions_json='{}'
            where task_id='11'""")
        conn.commit()
        def ledger():
            return [conn.execute('select * from '+table+' order by rowid').fetchall()
                    for table in ('memory_traces','memory_write_decisions')]
        before=ledger()
        for name in ('write-decisions','traces'):
            for limit in ('-1','+3'):
                check(name,'--limit',limit,raw=False)
                check(name,'--summary','--limit',limit,raw=False)
        assert ledger()==before
    print(count,'paired cli.main comparisons (text/JSON, exit codes) passed')
