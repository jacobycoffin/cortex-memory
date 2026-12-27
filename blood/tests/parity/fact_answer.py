"""Positive and negative evidence remain distinguishable from an unknown claim."""
from reader import Path, tempfile, isolate, read, json, subprocess
import os,sys

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'claims.db'
    s=isolate(tmp)(db);db.chmod(0o600)
    from _cortex_bench_src import negative_facts as nf,constraints as rules
    c=s._conn
    def script(name,*args):
        env=dict(HOME=tmp,HERMES_HOME=tmp,CORTEX_HOME=tmp,CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0',PATH='')
        return subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts'/name,'--db',db,*args],env=env,text=True,timeout=8).splitlines()
    def add(body,rule=False):
        uid,new=s.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')
        assert new
        if rule:rules.promote(s,uid,body,kind='hard_no')
        else:nf.record(s,uid,body)
        return uid
    results=set()
    def compare(q,check_script=False):
        want=nf.answer(s,q);want.pop('statement')
        before=c.serialize()
        got=read(db,'fact-answer',q)
        assert got==want and before==c.serialize(),(q,got,want)
        results.add(got['verdict'])
        if check_script:
            lines=[f"{got['verdict']}: {q}"]
            if got['support']:lines.append('  supported by: '+', '.join(x[:8] for x in got['support']))
            if got['deny']:lines.append('  denied by:    '+', '.join(x[:8] for x in got['deny']))
            assert script('negative_facts.py',q)==lines
    q='The bronze pump runs quietly.'
    opposite='The bronze pump does not run quietly.'
    compare(q);positive=add(q);compare(q);compare(opposite,True)
    other=add(opposite);compare(q,True);compare(opposite)
    add('Vault note: bronze pump runs quietly.')
    for query in ['The bronze pump never runs quietly.',"The bronze pump doesn't run quietly.",'The bronze pump runs quietly?', 'The bronze pumps run quietly.', 'Blue telescope']:
        compare(query)
    assert results=={'unknown','both','negative','affirmative'}
    rule=add('Never lock the garden gate.',True)
    add('Do not remove the silver lantern.',True)
    for query in ('locking the garden','silver lantern','a new orchard','gate and silver'):
        expected=rules.relevant(s,query)
        got=read(db,'constraint-check',query)
        assert got==[x.memory_id for x in expected]
        assert script('constraints.py','--check',query)==[f'{len(got)} constraint(s) bear on that',*[f'  [{x.kind}] {x.content[:80]}' for x in expected]]
    with c:
        c.execute("update memories set scope_json=json_object('channel','amber') where id in (?,?)",(other,rule))
    assert not read(db,'constraint-check','garden gate')
    assert read(db,'fact-answer',q)==dict(verdict='affirmative',support=[positive],deny=[])
    with c:c.execute("update memory_recall_memberships set revoked_at='2025-01-01' where memory_id=?",(positive,))
    assert read(db,'fact-answer',q)['verdict']=='unknown'
    s.close()
    print('four claim verdicts, negation, constraint overlap, two script projections, scope and revocation passed')
