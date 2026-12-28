"""Differential operator decisions (no provider, network or inferred labels)."""
from lifecycle import fixture, call, add, json

with fixture() as (s, db, c):
    ids = [add(s, f'The planetarium stored sample {i} in the western annex.') for i in range(10)]
    c.execute("update memories set approval_state='operator_approved',created_at='2001-01-01', updated_at='2001-01-01', importance=0.1, confidence=0.3")
    c.commit()
    for uid in ids[2:4]:
        s.set_state(uid, 'cold')
    c.execute("update memories set updated_at='2001-01-01'")
    c.commit()
    candidates = {x['memory']['id']:x for x in s.adaptive_pruning_candidates()}
    assert len(candidates)==len(ids), len(candidates)
    def propose(uid, action):
        item = candidates[uid]
        before = s.get_memory(uid)
        result, = call(db, 'propose-'+action, uid)
        assert s.get_memory(uid)==before
        assert result['score'] == item['relevance_score'] and result['prior_state']==before['state']
        decision = result['decision_id']
        evidence = json.loads(c.execute('select score_evidence_json from adaptive_pruning_decisions where decision_id=?',(decision,)).fetchone()[0])
        for k,v in item['score_evidence'].items():
            assert abs(v-evidence[k]) <= (0.0011 if 'days' in k else 0.000001), (k,v,evidence[k])
        call(db,'propose-'+action,uid,reject=True)
        return decision
    for i,action in enumerate(['cool','archive','keep','quarantine','archive']):
        a,b = ids[i*2:i*2+2]
        x,y = propose(a,action),propose(b,action)
        if i==4:
            call(db,'hold',a)
            call(db,'hold',b)
        if not i:
            c.execute("create trigger stop before insert on lifecycle_events begin select raise(abort,'stop'); end")
            call(db,'prune',x,reject=True)
            assert c.execute('select status from adaptive_pruning_decisions where decision_id=?',(x,)).fetchone()[0]=='proposed'
            c.execute('drop trigger stop')
        py = s.apply_adaptive_pruning(y)
        actual, = call(db,'prune',x)
        assert actual['status']==py['status'] and actual['state']==py.get('state')
        assert s.get_memory(a)['state']==s.get_memory(b)['state']
        call(db,'prune',x,reject=True)
        if actual['status']=='applied':
            assert s.undo_adaptive_pruning(y)['restored']
            assert call(db,'unprune',x)[0]['state']==s.get_memory(b)['state']
            call(db,'unprune',x,reject=True)
    print('pruning: 10 shadow scores; paired cool/archive/keep/unsupported quarantine/hold; rollback and undo passed')

# SQLite max(1.0, integer) may return an integer. A mixed history must not
# lose both ratios to integer division or admit a >0.25 pruning candidate.
from reader import read
from lifecycle import module
with fixture() as (s,db,c):
    cases=[(3,1,2,1),(1,1,0,0),(2,1,0,0),(2,1,0,1),(1,2,1,0),(2,2,1,0),(0,1,0,1),(0,1,1,2),(3,0,0,1),(5,2,2,0)]
    ids=[add(s,f'The northern stand holds sample number {i}.') for i in range(len(cases))]
    with c:
        c.executemany("update memories set approval_state='operator_approved',created_at='2001-01-01',updated_at='2001-01-01',importance=0.1,confidence=0.3,used_count=?,helpful_count=?,harmful_count=?,false_positive_count=? where id=?",[(*counts,uid) for counts,uid in zip(cases,ids)])
    with c:
        c.execute("update memories set approval_state='operator_approved'")
    all_items={x['memory']['id']:x for x in s.adaptive_pruning_candidates(relevance_threshold=1)}
    eligible={x['memory']['id'] for x in s.adaptive_pruning_candidates()}
    assert len(eligible)==6 and len(all_items)==10
    provider_candidate=module('relevance_pruning')._provider_candidate
    def compare_rows(limit=50,excluded=()):
        before=c.serialize()
        expected=[provider_candidate(x) for x in s.adaptive_pruning_candidates()
                  if x['memory']['id'] not in excluded][:limit]
        actual=read(db,'pruning-preview',str(limit))
        assert before==c.serialize()
        for got,want in zip(actual,expected,strict=True):
            del want['content']  # preview must never return it
            evidence=got.pop('score_evidence')
            ref=want.pop('score_evidence')
            assert got==want and evidence.keys()==ref.keys(),(got,want)
            for key in ref:
                assert abs(evidence[key]-ref[key]) <= (0.0011 if 'days' in key else 0.000001),key
    for limit in (1,3,6,50):
        compare_rows(limit)
    for invalid in ('0','51','-1','bad'):
        read(db,'pruning-preview',invalid,reject=True)
    for uid in ids:
        if uid not in eligible:
            before=c.serialize()
            call(db,'propose-cool',uid,reject=True)
            assert c.serialize()==before
            continue
        decision,=call(db,'propose-cool',uid)
        assert decision['score']==all_items[uid]['relevance_score']
        evidence=json.loads(c.execute('select score_evidence_json from adaptive_pruning_decisions where memory_id=?',(uid,)).fetchone()[0])
        for key in ('helpfulness_ratio','harmful_rate'):
            assert evidence[key]==all_items[uid]['score_evidence'][key]
        compare_rows()
    assert c.execute('select count(*) from adaptive_pruning_runs').fetchone()[0]==6
    print('mixed histories: six exact scores, four threshold refusals, ordered metadata and pending exclusions passed')

# The 5000-row scan is before the pending-version check and score cut.
with fixture() as (s,db,c):
    seed=add(s,'The wooden drawer is in the western annex.')
    with c:
        c.execute("update memories set pinned=1 where id=?",(seed,))
        c.executemany("""insert into memories(id,content,content_hash,created_at,updated_at,observed_at,
            importance,confidence,approval_state,record_role,used_count,helpful_count)
            values(?,?,?,'2001-01-01','2001-01-01','2001-01-01',0.1,0.3,'operator_approved','canonical',?,?)""",
            [(f'row{i:04}',f'Fixture drawer {i}',str(i),int(i<5000),int(i<5000)) for i in range(1,5002)])
        assert c.execute("select count(*) from memory_recall_memberships where memory_id like 'row%'").fetchone()[0]==5001
    def window(ids):
        assert [x['memory']['id'] for x in s.adaptive_pruning_candidates()]==ids
        assert [x['memory_id'] for x in read(db,'pruning-preview')]==ids
    window(['row5000'])
    call(db,'propose-cool','row5000')
    window([])
    with c:
        c.execute("update memories set pinned=1 where id='row0001'")
    window(['row5001'])
    call(db,'hold','row5001')
    assert read(db,'pruning-preview')==[]
    print('pruning preview: 5001-row admission boundary, pending version, pin and legal hold passed')

# Candidates and proposals share the provider's stricter visibility fence.
# Ineligible rows must not be disclosed, scored into preview, or proposed.
with fixture() as (s, db, c):
    ids = [add(s, f'The eastern archive stores sample number {i}.') for i in range(11)]
    control = ids[0]
    hidden = ids[1:]
    with c:
        c.execute("update memories set approval_state='operator_approved',created_at='2001-01-01',updated_at='2001-01-01',importance=0.1,confidence=0.3")
        c.execute("update memories set approval_state='unreviewed' where id=?", (ids[1],))
        c.execute("update memories set scope_json=? where id=?", (json.dumps({'channel': 'amber'}), ids[2]))
        c.execute("update memories set context_mode='context_dependent' where id=?", (ids[3],))
        c.execute("update memories set dirty=1 where id=?", (ids[4],))
        c.execute("update memories set record_role='evidence' where id=?", (ids[5],))
        c.execute("update memories set valid_to='2000-01-01' where id=?", (ids[6],))
        c.execute("update memories set valid_from='2999-01-01' where id=?", (ids[7],))
        c.execute("insert into memory_dependencies(memory_id,evidence_id,created_at) values(?,?,datetime('now'))", (ids[8], control))
        c.execute("update memories set supersedes_id=? where id=?", (ids[9], control))
        c.execute("insert into edges(src_id,dst_id,relation,created_at,last_reinforced_at) values(?,?,'supersedes',datetime('now'),datetime('now'))", (control, ids[10]))
    assert set(hidden) <= {x['memory']['id'] for x in s.adaptive_pruning_candidates(relevance_threshold=1)}
    before = c.serialize()
    assert [x['memory_id'] for x in read(db, 'pruning-preview')] == [control]
    assert c.serialize() == before
    for uid in hidden:
        before = c.serialize()
        call(db, 'propose-cool', uid, reject=True)
        assert c.serialize() == before
    decision, = call(db, 'propose-cool', control)
    assert decision['prior_state'] == 'active'
    assert read(db, 'pruning-preview') == []
    print('pruning candidate eligibility: provider privacy fence aligns preview and proposals without disclosure passed')
