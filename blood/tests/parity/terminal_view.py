"""One-shot terminal bytes against pinned Rust built offline; never watch a live store."""
from datetime import datetime, timezone, timedelta
from lifecycle import fixture,add,subprocess
from reader import ROOT,Path

oracle=ROOT/'.blood/rust-target/debug/cortex-view'
with fixture() as (s,db,c):
    env=dict(PATH='',HOME=str(db.parent),NO_COLOR='1')
    count=0
    def compare(*args,code=0):
        global count
        before=c.serialize()
        commands=[[oracle,'--db',db],[oracle.with_name('cortex-rs'),'--db',db],[ROOT/'cortex-bin','--terminal',db]]
        results=[subprocess.run([*cmd,*args,'--once'],capture_output=True,env=env,timeout=10) for cmd in commands]
        a,combined,b=results
        assert combined.returncode==a.returncode and combined.stdout==a.stdout,(combined,a)
        assert a.returncode==b.returncode==code and a.stdout==b.stdout,(args,a,b)
        assert not b.stderr and before==c.serialize()
        count+=1
    compare('pulse')
    compare('dream')
    mid=add(s,'The project uses the harbor map.')
    clock=datetime.now(timezone.utc).replace(microsecond=0)
    start=(clock-timedelta(days=4)).isoformat()
    with c:
        for i in range(5):
            for j in range(4):
                c.execute('INSERT INTO usage_records(usage_id,task_id,memory_id,created_at,used) VALUES(?,?,?,?,?)',
                          (f'{i}-{j}',str(i),mid,(clock-timedelta(hours=6-i)).isoformat(),int(j<i)))
        for i in range(7):
            c.execute("INSERT INTO recall_runs(recall_id,mode,requested_limit,token_budget,created_at) VALUES(?,'default',6,700,?)",
                (str(i),(clock-timedelta(minutes=i%3+3)).isoformat()))
        c.execute("INSERT INTO sleep_runs(run_id,mode,status,cutoff_at,started_at,episodes_scanned,association_proposals,edge_decay_proposals) VALUES('amber','shadow','running',?,?,4,4,2)",(start,start))
        c.execute("INSERT INTO episodes(user_content,assistant_content,created_at,content_hash) VALUES('fixture','fixture',?,'one')",(start,))
        c.execute("INSERT INTO sleep_episode_state(episode_id,first_replayed_at,last_replayed_at,last_run_id) VALUES(1,?,?,'amber')",(start,start))
        for i,kind in enumerate(('edge_downscale','association','association_reinforcement')):
            c.execute("INSERT INTO sleep_proposals(proposal_id,run_id,kind,rationale,created_at) VALUES(?,'amber',?,'fixture',?)",(str(i),kind,start))
        c.execute("INSERT INTO sleep_state_changes(run_id,memory_id,prior_state,next_state,created_at) VALUES('amber',?,'active','cold',?)",(mid,start))
    for cols,rows in ((1,1),(3,2),(5,1),(40,6),(400,1)):
        for flags in ([],['--ascii']):
            compare('pulse','--cols',str(cols),'--rows',str(rows),*flags)
    for val in ('0','401','-1','bad'):
        compare('pulse','--cols',val,code=2)
    compare('pulse','--cols=9','--rows=2')
    compare('dream','--run-id=amber')
    compare('dream','--run-id','missing')
    for mode,status,changes in [('shadow','running',0),('shadow','failed',0),('apply','completed',0),
                                ('apply','completed',3),('apply','failed',0),('apply','reverted',0),('apply','revert_partial',0)]:
        with c:
            c.execute('UPDATE sleep_runs SET mode=?,status=?,applied_changes=?,completed_at=?',
                      (mode,status,changes,None if status=='running' else clock.isoformat()))
        compare('dream')
        compare('dream','--ascii','--run-id','amber')
        compare('pulse','--ascii','--cols','7','--rows','2')
    with c:
        c.execute('UPDATE sleep_state_changes SET reversed_at=?',(start,))
        c.execute('UPDATE sleep_runs SET completed_at=?',(start,))
    compare('dream')
    compare('pulse')
    print(count,'paired Rust one-shot terminal outputs and exits; store unchanged')
