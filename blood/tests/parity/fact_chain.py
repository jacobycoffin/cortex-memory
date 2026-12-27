"""Fact-level ordered evidence, redacted step projection and aggregate report."""
from reader import Path, tempfile, isolate, read, json, subprocess
from datetime import datetime,timezone
import os,sys

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'history.db'
    store=isolate(tmp)(db)
    db.chmod(0o600)
    c=store._conn
    from _cortex_bench_src import provenance,dispute
    def report():
        state=c.serialize()
        got,=read(db,'provenance-report')
        assert state==c.serialize()
        assert got==provenance.report(store)
        env=dict(HOME=tmp,HERMES_HOME=tmp,CORTEX_HOME=tmp,CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0',PATH='')
        out=subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/provenance.py','--db',db],env=env,text=True,timeout=8)
        assert out==f"{got['steps']} linked step(s) across {got['memories']} memories: {got['by_kind']}\n"
    def check(uid):
        steps=provenance.chain(store,uid).steps
        before=c.serialize()
        actual=read(db,'fact-chain',uid)
        assert actual==[dict(kind=x['kind'],at=x['at']) for x in steps],(actual,steps)
        assert before==c.serialize()
    report()
    a,b=[store.add_memory(f'The {name} lantern uses an amber lens.',source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')[0] for name in ('harbor','orchard')]
    check(a);check('unknown')
    with c:c.execute('update memories set supersedes_id=? where id=?',(b,a))
    for year,kind in [(2028,'approved'),(2025,'merged'),(2024,'anything')]:
        assert provenance.link(store,a,kind,detail='private detail',at=datetime(year,1,1,tzinfo=timezone.utc))
    check(a)
    assert store.add_edge(a,b,'related',evidence_type='manual',explanation='fixture')
    assert dispute.mark(store,b,a,reason='private disagreement')
    check(a);report()
    assert not read(db,'fact-chain',b)  # direct visibility excludes superseded rows
    with c:c.execute('update memories set supersedes_id=NULL where id=?',(a,))
    check(b)
    with c:c.execute("update memories set scope_json=json_object('channel','amber') where id=?",(a,))
    assert not read(db,'fact-chain',a)
    with c:
        c.execute("update memories set scope_json='{}' where id=?",(a,))
        c.execute("update memory_recall_memberships set revoked_at='2025-01-01' where memory_id=?",(a,))
    assert not read(db,'fact-chain',a)
    store.close()
    print('fact chronology, aggregate script, disputed/linked evidence and visibility controls passed')
