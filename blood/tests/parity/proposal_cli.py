"""Compare private Sleep queues and normalized review ledgers, never live stores."""
import contextlib, io, sys, sqlite3
from unittest.mock import patch
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add

with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    from _cortex_bench_src import cli
    a,b = [Path(tmp)/name for name in ('reference.db','native.db')]
    store = Store(a)
    x,y = [add(store, 'The cedar workshop uses '+noun) for noun in ('blue roof tiles.', 'a brass hinge.')]
    c = store._conn
    with c:
        c.execute("insert into sleep_runs(run_id,mode,status,cutoff_at,started_at) values('run','shadow','running','2020-01-01','2020-01-02')")
        for pid,kind,src,dst in [('north','context_review',x,None),('nook','association',x,y),('west','lifecycle',y,None)]:
            c.execute("insert into sleep_proposals(proposal_id,run_id,kind,src_id,dst_id,rationale,created_at) values(?,'run',?,?,?,'Check the source.',datetime('now'))",(pid,kind,src,dst))
    n = sqlite3.connect(b)
    n.row_factory = sqlite3.Row
    c.backup(n)
    b.chmod(0o600)
    def native(*args):
        return subprocess.run([ROOT/'cortex-bin','--db',b,'proposals',*args],capture_output=True,text=True,
                              env=dict(PATH='',HOME=tmp),timeout=8)
    def snapshot(db):
        decisions=[]
        for row in db.execute('select * from operator_review_decisions order by rowid'):
            obj=dict(row)
            for key in ('review_id','created_at'): del obj[key]
            obj['reversed_at']=bool(obj['reversed_at'])
            for key in obj:
                if key.endswith('_json'): obj[key]=json.loads(obj[key])
            decisions.append(obj)
        return decisions,[tuple(r) for r in db.execute('select proposal_id,status from sleep_proposals order by rowid')],[tuple(r) for r in db.execute('select id,state,protected from memories order by id')]
    def paired(*args,undo=None):
        stream=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory','--db',str(a),'proposals',*args,*([undo[0]] if undo else [])]),contextlib.redirect_stdout(stream):
            assert cli.main()==0
        p=native(*args,*([undo[1]] if undo else []))
        assert p.returncode==0,(args,p.returncode,p.stderr)
        pairs=[]
        if '--json' in args:
            left,right=json.loads(stream.getvalue()),json.loads(p.stdout)
            for u,v in zip(left.get('decided',[]),right.get('decided',[]),strict=True):
                pairs.append((u.pop('review_id'),v.pop('review_id')))
            assert left==right,(left,right)
        else: assert p.stdout==stream.getvalue(),(p.stdout,stream.getvalue())
        for u,v in zip(snapshot(c)[0],snapshot(n)[0],strict=True):
            assert u==v,[(k,u[k],v[k]) for k in u if u[k]!=v[k]]
        assert snapshot(c)[1:]==snapshot(n)[1:]
        return pairs
    paired('--json','--kind=context_review','--limit=0')
    paired('list','--limit','-2','--json')
    paired('--limit=+2','list')
    paired('--json','--limit','1','--limit=1001')
    before=snapshot(n)
    for args in [('skip','no'),('skip','west','missing'),('skip','west','west'),('approve','west'),('skip','north','--reason','password='+'x'*32)]:
        assert native(*args).returncode==2,args
        assert snapshot(n)==before
    with n: n.execute("create trigger stop before update of status on sleep_proposals begin select raise(abort,'stop'); end")
    assert native('skip','wes').returncode==2 and snapshot(n)==before
    with n: n.execute('drop trigger stop')
    ids=paired('skip','nor','noo','--json','--reason','Keep separate')
    for pair in reversed(ids):
        paired('undo',undo=pair)
        paired('undo',undo=pair)
    pair,=paired('approve','we','--action=keep','--json')
    paired('undo',undo=pair)
    def history(db):
        return [[tuple(row) for row in db.execute(sql)] for sql in (
            'select memory_id,content,state,confidence,valid_from,valid_to,system_to is null,reason,source_ref from memory_versions order by rowid',
            'select memory_id,from_state,to_state,reason,retention_score from lifecycle_events order by rowid')]
    for action in ('archive','trash','quarantine'):
        pair,=paired('approve','nor','--action',action,'--reason','Retire example','--json')
        assert history(c)==history(n),(history(c),history(n))
        paired('undo',undo=pair)
        assert history(c)==history(n)
    with n: n.execute('update memories set pinned=1 where id=?',(x,))
    state=snapshot(n),history(n)
    assert native('approve','nor','--action','archive').returncode==2 and (snapshot(n),history(n))==state
    with n: n.execute('update memories set pinned=0 where id=?',(x,))
    with n: n.execute("create trigger reject_move before insert on lifecycle_events begin select raise(abort,'stop'); end")
    assert native('approve','nor','--action','archive').returncode==2 and (snapshot(n),history(n))==state
    with n: n.execute('drop trigger reject_move')
    for db in (c,n):
        with db:
            db.execute("insert into sleep_proposals(proposal_id,run_id,kind,src_id,dst_id,rationale,created_at) values('fold','run','consolidation',?,?,'Compare pair',datetime('now'))",(x,y))
    pair,=paired('approve','fold','--action=archive','--json')
    assert history(c)==history(n)
    assert dict(n.execute('select id,state from memories'))=={x:'active',y:'archived'}
    with n: n.execute("update memories set updated_at='2099-01-01' where id=?",(y,))
    stale=snapshot(n),history(n)
    assert json.loads(native('undo',pair[1]).stdout) is False and (snapshot(n),history(n))==stale
    with n: n.execute('update memories set updated_at=(select created_at from operator_review_decisions where review_id=?) where id=?',(pair[1],y))
    paired('undo',undo=pair)
    assert history(c)==history(n)
    print('Paired state changes, consolidation destination, versions, events, stale undo, pin and rollback passed')
    def links(db):
        edges=[tuple(row) for row in db.execute('select src_id,dst_id,relation,weight,evidence_count from edges order by relation')]
        evidence=[(*row[:5],json.loads(row[5])) for row in db.execute("select src_id,dst_id,relation,evidence_type,summary,metadata_json from edge_evidence where evidence_type='operator_review'")]
        return edges,evidence
    for db in (c,n):
        with db: db.execute("update memories set approval_state='operator_approved'")
    with n: n.execute("update memory_recall_memberships set revoked_at='2026-01-01' where memory_id=?",(x,))
    assert native('approve','noo').returncode==2 and links(n)==([],[])
    with n: n.execute("update memory_recall_memberships set revoked_at=NULL where memory_id=?",(x,))
    with n: n.execute("update memories set scope_json=? where id=?",(json.dumps({'channel':'other'}),x))
    assert native('approve','noo').returncode==2 and links(n)==([],[])
    with n: n.execute("update memories set scope_json='{}' where id=?",(x,))
    for reason in ('','same_subject','same_context','a_supports_b','b_supports_a','meaningful_dependency','useful_together'):
        opts=['--reason',reason] if reason else []
        pair,=paired('approve','noo','--json',*opts)
        assert links(n)==links(c) and len(links(n)[0])==1,(links(n),links(c))
        paired('undo',undo=pair)
        assert links(n)==links(c)==([],[])
    for db in (c,n):
        with db:
            db.execute("update sleep_proposals set kind='association_reinforcement',score=.8 where proposal_id='nook'")
            db.execute("insert into edges values(?,?, 'related',.4,2,'2026-01-01','2026-01-02')",(y,x))
    pair,=paired('approve','noo','--reason','reinforce_existing','--json')
    assert links(n)==links(c) and links(n)[0]==[(y,x,'related',.8,3)]
    with n: n.execute('update edges set weight=.6')
    assert json.loads(native('undo',pair[1]).stdout) is False and links(n)[0][0][3]==.6
    with n: n.execute('update edges set weight=.8')
    paired('undo',undo=pair)
    assert links(n)==links(c)==([(y,x,'related',.4,2)],[])
    for db in (c,n):
        with db: db.execute('delete from edges')
    print('Association reasons, directional evidence, reinforcement, scope rejection and undo passed')
    cmd=('approve','--kind','edge_downscale')
    paired(*cmd)
    for db in (c,n):
        with db:
            for rel in ('related','co_used'):
                db.execute("insert into edges values(?,?,?,0.4,1,'2020-01-01','2020-01-02')",(x,y,rel))
            for i,rel in enumerate(('related','co_used','related')):
                db.execute("insert into sleep_proposals(proposal_id,run_id,kind,src_id,dst_id,rationale,details_json,created_at) values(?,'run','edge_downscale',?,?,'Reduce weight',?,?)",
                    ('edge'+str(i),x,y,json.dumps(dict(relation=rel,next_weight=.3,prior_weight=.4)),'2020-01-0'+str(i+1)))
    def edges(db):
        return [tuple(r) for r in db.execute('select * from edges order by relation')]
    explicit=paired('approve','edge1','edge0','--json','--reason','Retire weak links')
    assert edges(c)==edges(n) and all(r[3]==.3 for r in edges(n))
    for pair in explicit:
        paired('undo',undo=pair)
        assert edges(c)==edges(n)
    before=snapshot(n),edges(n)
    paired(*cmd)
    assert before==(snapshot(n),edges(n))
    for corrupt in ["update sleep_proposals set details_json=json_set(details_json,'$.next_weight',.2) where proposal_id='edge1'",
                    "update sleep_proposals set details_json=json_remove(details_json,'$.next_weight') where proposal_id='edge0'",
                    "delete from edges where relation='related'", "update edges set weight=.42"]:
        with n: n.execute(corrupt)
        state=snapshot(n),edges(n)
        assert native(*cmd,'--apply').returncode==2 and (snapshot(n),edges(n))==state
        c.backup(n)
    with n: n.execute("create trigger disrupt after update of status on sleep_proposals begin update edges set weight=.7; end")
    assert native('approve','edge1').returncode==2 and (snapshot(n),edges(n))==before
    assert native(*cmd,'--apply').returncode==2 and (snapshot(n),edges(n))==before
    with n: n.execute('drop trigger disrupt')
    paired(*cmd,'--apply')
    assert edges(c)==edges(n) and all(r[3]==.3 for r in edges(n))
    def reviews(db):
        return [r[0] for r in db.execute("select review_id from operator_review_decisions where action='approve' and reversed_at is null order by rowid desc")]
    pairs=list(zip(reviews(c),reviews(n),strict=True))
    assert len(pairs)==3 and json.loads(native('undo',pairs[-1][1]).stdout) is False
    for pair in pairs:
        paired('undo',undo=pair)
        assert edges(c)==edges(n)
    assert edges(n)==before[1]
    print('Bulk edge review: preview, duplicate targets, apply, full-key verification, rollback, undo passed')
    paired('skip','wes')
    with n: n.execute("update memories set updated_at='2099-01-01' where id=?",(y,))
    stale=snapshot(n)
    last=n.execute('select review_id from operator_review_decisions order by rowid desc limit 1').fetchone()[0]
    assert json.loads(native('undo',last).stdout) is False and snapshot(n)==stale
    store.close(); n.close()
print('Sleep CLI filtered listing, keep, denial, ledger, atomic rollback, stale and repeated undo passed')
