"""Pinned review CLI on two independent synthetic queues."""
import contextlib, io, sys
from unittest.mock import patch
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src import cli
    exe=ROOT/'cortex-bin'
    env=dict(HOME=tmp,PATH='')
    a,b=[Path(tmp)/name for name in ('oracle.db','native.db')]
    stores=[Store(x) for x in (a,b)]
    for db in (a,b):
        db.chmod(0o600)
        for uid,body in [('north','The observatory uses a brass astrolabe.'),('nook','The workshop door opens on Tuesday.'),('west','The violet lantern hangs above the pier.')]:
            subprocess.run([exe,'--write-db',db,'stage',uid,body],env=env,check=True,timeout=8)
    def native(*args):
        return subprocess.run([exe,'--db',b,'review',*args],env=env,capture_output=True,text=True,timeout=8)
    def paired(*args):
        stream=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory','--db',str(a),'review',*args]),contextlib.redirect_stdout(stream):
            assert cli.main()==0
        if args[0]=='approve' and len(args)>2:
            preview=native('preview-approve',*args[1:])
            assert preview.returncode==0,preview
            token=json.loads(preview.stdout)[0]['confirmation']
            p=native('confirm-approve',token,*args[1:])
        else:
            p=native(*args)
        assert p.returncode==0,(args,p.returncode)
        got,want=json.loads(p.stdout),json.loads(stream.getvalue())
        for rows in (got,want):
            for row in rows:
                row.pop('last_seen_at',None)
                if row.get('memory_id'):row['memory_id']=True
        assert got==want,(args,got,want)
    def ledger(store):
        return [tuple(x) for x in store._conn.execute('select p.proposal_id,p.status,p.decision_action,p.decision_note,d.reason_text from memory_creation_proposals p left join operator_review_decisions d on d.review_id=p.review_id order by 1')]
    for store in stores:
        with store._conn as conn:
            conn.execute("update memory_creation_proposals set first_seen_at='2025-01-01', last_seen_at=case when proposal_id='north' then '2025-02-01' else '2025-01-02' end")
    paired('list')
    paired('--limit=-1')
    paired('list','--limit','2','--limit','-4')
    paired('list','--limit=+2')
    paired('--limit=0')
    paired('--limit','2','list')
    c=stores[1]._conn
    before=ledger(stores[1])
    assert native('reject','no').returncode!=0
    c.execute("create trigger late before update of reason_text on operator_review_decisions begin select raise(abort,'late');end")
    c.commit()
    assert native('approve','we','--reason=failed').returncode!=0
    assert ledger(stores[1])==before and not c.execute('select 1 from memories').fetchone()
    c.execute('drop trigger late');c.commit()
    paired('reject','nor','--reason','operator check')
    paired('approve','we')
    paired('list','--limit=9999')
    assert ledger(stores[0])==ledger(stores[1])
    for db in (a,b):
        for uid,body in [('east','The red orchard grows pears in winter.'),('south','The south trail uses granite markers.'),('dock','The harbor crane lifts copper ingots.')]:
            subprocess.run([exe,'--write-db',db,'stage',uid,body],env=env,check=True,timeout=8)
    before=ledger(stores[1])
    for targets in [('ea','east'),('so','absent'),('dock',''),('ea','so','--reason','password='+'x'*32)]:
        assert native('approve',*targets).returncode==2 and ledger(stores[1])==before
    with c:
        c.execute("create trigger late_batch after insert on operator_review_decisions when new.proposal_id='east' begin select raise(abort,'late');end")
    state=c.serialize()
    assert native('approve','so','ea').returncode==2 and state==c.serialize()
    with c:
        c.execute('drop trigger late_batch')
        c.execute("update memory_creation_proposals set candidate_json=json_set(candidate_json,'$.scope.channel','restricted') where proposal_id='east'")
    state=c.serialize()
    assert native('approve','ea').returncode==2 and state==c.serialize()
    with c:
        c.execute("update memory_creation_proposals set candidate_json=json_remove(candidate_json,'$.scope') where proposal_id='east'")
    def refused(*args):
        before=c.serialize()
        result=native(*args)
        assert result.returncode==2 and not result.stdout and before==c.serialize(),(args,result)
    def preview(*ids):
        before=c.serialize()
        result=native('preview-approve',*ids)
        assert result.returncode==0 and before==c.serialize(),result
        obj=json.loads(result.stdout)[0]
        assert [(x['proposal_id'],x['content']) for x in obj['proposals']]==[
            (uid,c.execute('select content from memory_creation_proposals where proposal_id=?',(uid,)).fetchone()[0]) for uid in ids if not uid.startswith('--')]
        return obj['confirmation']
    refused('approve','south','east')
    refused('preview-approve','south','east','--limit=1')
    refused('preview-approve','so','east')
    token=preview('south','east')
    for ids in [('south',),('east','south'),('south','east','dock'),('south','east','--reason=changed'),('south','east','--limit=1')]:
        refused('confirm-approve',token,*ids)
    with c:
        c.execute('create table legal_holds(memory_id text,released_at text)')
        c.execute("insert into legal_holds values('east',null)")
    refused('confirm-approve',token,'south','east')
    with c:
        c.execute('drop table legal_holds')
        c.execute("update memory_creation_proposals set recurrence_count=recurrence_count+1 where proposal_id='east'")
    refused('confirm-approve',token,'south','east')
    token=preview('south','east')
    with c:
        c.execute("create trigger late_batch after insert on operator_review_decisions when new.proposal_id='east' begin update memory_creation_proposals set content='changed' where proposal_id='south';end")
    refused('confirm-approve',token,'south','east')
    with c:
        c.execute('drop trigger late_batch')
        c.execute("update memory_creation_proposals set context_mode='contextual' where proposal_id='east'")
    refused('confirm-approve',token,'south','east')
    with c:
        c.execute("update memory_creation_proposals set context_mode='standalone' where proposal_id='east'")
    paired('approve','south','east','--reason=explicit pair')
    paired('reject','noo','do')
    assert ledger(stores[0])==ledger(stores[1])
    # Negative control: the reference ignores the visible queue limit and
    # even a supplied prefix for approve-all. It is not an explicit ID set.
    for db in (a,b):
        for uid,body in [('arch','The observatory dome uses bronze panels.'),('basin','The pottery studio stores river clay.'),('cabin','The mountain cabin uses a tin roof.')]:
            subprocess.run([exe,'--write-db',db,'stage',uid,body],env=env,check=True,timeout=8)
    paired('list','--limit=1')
    args=['approve-all','arch','--limit=1']
    state=c.serialize()
    p=native(*args)
    assert p.returncode==2 and not p.stdout and c.serialize()==state
    stream=io.StringIO()
    with patch.object(sys,'argv',['cortex-memory','--db',str(a),'review',*args]),contextlib.redirect_stdout(stream):
        assert cli.main()==0
    rows=json.loads(stream.getvalue())
    assert sorted(r['proposal_id'] for r in rows)==['arch','basin','cabin']
    assert all(r['memory_id'] and stores[0].get_memory(r['memory_id'])['approval_state']=='operator_approved' for r in rows)
    refused('approve-all')
    token=preview('arch','--limit=1')
    assert native('confirm-approve',token,'arch','--limit=1').returncode==0
    assert sorted(x[0] for x in ledger(stores[1]) if x[1]=='pending')==['basin','cabin']
    refused('confirm-approve',token,'arch','--limit=1')
    print('approve-all arch --limit=1: Python approved',len(rows),'native refused without mutation')
    print('review: list limits, explicit sets, prefixes, scope, reasons, rollback passed')