"""No provider, real store, daemon or timer. Exercise the headless lifecycle."""
from lifecycle import fixture, call, add, module, ROOT, subprocess, json


def sleep(db, *args):
    p = subprocess.run([ROOT/'cortex-bin','--db',db,'sleep',*args],env={'HOME':str(db.parent),'PATH':''},
                       capture_output=True,timeout=12)
    assert p.returncode == 0, (p.returncode,p.stderr)
    return json.loads(p.stdout)


with fixture() as (s,db,c):
    a,b,z = [add(s,'The observatory stores the blue telescope inside the northern cabinet'+suffix)
             for suffix in ('.',' upstairs.', ' at night.')]
    with c:
        c.execute("update memories set created_at='2000-01-01', used_count=3 where id=?",(a,))
        c.execute("insert into pruning_regret(memory_id,query,score,restored,created_at) values(?,'',1,1,'2020')",(a,))
        c.execute("update memories set created_at='2000-01-01' where id!=?",(a,))
    for n in (0,1,50):
        plan = module('replay_schedule').schedule(s,per_night=n).as_dict()
        got, = call(db,'replay-schedule',str(n))
        assert got==plan,(got,plan)
    for _ in range(2):
        assert call(db,'enqueue',a)==[dict(state='queued',attempts=0)]
    call(db,'enqueue',b)
    with c:
        c.execute("insert into idle_runs(run_id,started_at) values('hold',datetime('now'))")
    assert not call(db,'sweep')[0]['run']
    with c:
        c.execute("update idle_runs set started_at='2020-01-01'")
        c.execute("insert into episodes(session_id,user_content,assistant_content,created_at,content_hash) values('x','blue','lens',datetime('now'),'episode')")
    assert not call(db,'idle')[0]['run']
    with c:
        c.execute("update episodes set created_at='2020-01-01'")
        c.execute("update memories set stranded=1 where id=?",(b,))
    for i in range(3):
        result,=call(db,'sweep')
        assert result['done']==int(i==0) and result['failed']==1 and result['parked']==int(i==2),result
    assert c.execute('select sum(member_count) from consolidation_runs where dry_run').fetchone()[0]==1
    with c:
        c.execute('update memories set stranded=0')
    assert call(db,'enqueue',b)==[dict(state='queued',attempts=0)]
    assert call(db,'sweep')[0]['done']==1
    assert not c.execute('select * from memories where state!=?',('active',)).fetchall()
    print('PASS: regret-ranked plans, idle checks, queue shadow sweep, retries and parking')

with fixture() as (s,db,c):
    a,b,d,x,y = [add(s,t) for t in ('The harbor bridge uses blue lanterns.', 'The ferry crosses the harbor at sunset.',
                                    'The chart marks the copper pier.', 'The chart lists two beacons.', 'The tide rises at noon.')]
    with c:
        c.execute("insert into edges values(?,?,'related',.5,2,'2000','2001')",(a,b))
        c.execute("update memories set dirty=1 where id in (?,?)",(x,y))
        c.execute("insert into memory_dependencies(memory_id,evidence_id,created_at) values(?,?,'2000')",(x,a))
        c.execute("update memories set kind='prospective' where id=?",(d,))
        c.execute("insert into prospective_items(memory_id,due_at,created_at,updated_at) values(?,'2020-01-01','2000','2000')",(d,))
    assert call(db,'due')[0]['memory_id']==d
    assert sleep(db)['summary_candidates']==1
    assert sleep(db)['dependency_candidates']==2
    rows = {r[0]:json.loads(r[1]) for r in c.execute("select src_id,details_json from sleep_proposals where kind='dependency_repair'")}
    assert len(rows)==2
    for item in s.repair_dependencies(dry_run=True)['proposals']:
        assert rows[item['memory_id']]=={k:item[k] for k in ('action','confidence')}
    assert c.execute("select count(*) from sleep_proposals where kind='dependency_repair'").fetchone()[0]==2
    with c:
        c.execute("update summary_candidate_sources set excerpt='earlier' where memory_id=?",(a,))
    assert len(module('summary_regen').plan(s).stale)==1
    call(db,'regenerate',' ',reject=True)
    change,=call(db,'regenerate','operator')
    assert change['applied']==change['created']==1,change
    assert len(module('summary_regen').plan(s).current)==1
    assert call(db,'undo-regenerate',change['run_id'])==[dict(restored=1)]
    call(db,'undo-regenerate',change['run_id'],reject=True)
    assert len(module('summary_regen').plan(s).stale)==1
    with c:
        c.execute("update prospective_items set status='completed'")
        c.execute("update memories set state='suppressed' where id=?",(a,))
        for i in range(2):
            for uid in (a,b,d):
                c.execute("insert into usage_records(usage_id,task_id,session_id,memory_id,used,outcome,attribution,created_at) values(?,?,?,?,1,'helpful',.6,'2020-01-01')",(str(i)+uid,str(i),str(i),uid))
    assert not call(db,'due')
    result=sleep(db,'--mode','apply','--apply')
    assert result['evidence_added']==result['association_proposals']==result['summary_candidates']==0,result
    assert call(db,'regenerate','operator')[0]['created']==0
    assert not c.execute("select * from edges where relation='sleep_replay'").fetchall()
    print('PASS: due commitments, dependency proposals, summary regeneration and undo, forgotten replay exclusion')

with fixture() as (s,db,c):
    dependent = add(s,'The lens must be shipped by rail.')
    def write(action, text):
        r=subprocess.run([ROOT/'cortex-bin','--write-db',db.resolve(),action,'lens',text],
                         capture_output=True,env={'HOME':str(db.parent),'PATH':''},timeout=10)
        assert r.returncode==0,(action,r.returncode)
    write('remember','The lens is in the red cabinet.')
    with c:
        c.execute("insert into memory_dependencies(memory_id,evidence_id,created_at) values(?,'lens','2000')",(dependent,))
    write('correct','The lens is in the blue cabinet.')
    assert sleep(db)['dependency_candidates']==1
    assert list(map(tuple,c.execute("select content,system_to is null from memory_versions where memory_id='lens' order by version_id")))==[
        ('The lens is in the red cabinet.',0),('The lens is in the blue cabinet.',1)]
    assert c.execute("select count(*) from sleep_proposals where kind='dependency_repair' and status='proposed'").fetchone()[0]==1
    print('PASS: local correction preserves both versions and queues dependent review')

with fixture() as (s,db,c):
    a,b,d,z = [add(s,t) for t in ('The bridge is on Elm Street.', 'The canal passes the western lock.',
                                  'The replacement path uses Cedar Road.', 'This needs a wider hinge.')]
    with c:
        c.execute("update memories set context_mode='context_dependent',metadata_completeness=.4 where id=?",(z,))
        for i in range(2):
            for uid in (a,b,d):
                c.execute("insert into usage_records(usage_id,task_id,session_id,memory_id,used,outcome,attribution,created_at) values(?,?,?,?,1,'helpful',.6,'2020-01-01')",(str(i)+uid,str(i),str(i),uid))
    report=sleep(db)
    assert report['context_review_candidates']==1 and report['association_proposals']==3,report
    with c:
        c.execute("update memories set supersedes_id=? where id=?",(a,d))
        c.execute("update sleep_proposals set status='operator_denied' where kind='association' and src_id!=? and dst_id!=?",(a,a))
    result=sleep(db,'--mode','apply','--apply')
    assert result['association_proposals']==0 and not c.execute("select 1 from edges where relation='sleep_replay'").fetchall()
    print('PASS: context review preserved, historical evidence cannot reapply superseded or denied pairs')
