"""Compare aggregate project backfill plans, never change scope."""
from reader import add, isolate, read, Path, tempfile, json, subprocess
from collections import Counter
import sys
import os

with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp)/'projects.db'
    store = isolate(tmp)(path)
    path.chmod(0o600)
    from _cortex_bench_src import project_scope
    c = store._conn
    names = ['Orchid','Amber','Brass']
    def preview(limit):
        before = c.serialize()
        actual, = read(path,'project-plan',json.dumps(dict(candidates=names,limit=limit)))
        assert before == c.serialize()
        return actual
    for body in ['Tools live in src/Orchid/main.py.', 'Amber Amber Amber', 'Check src/Amber/main.py.',
                 'See docs/Orchid.md and docs/Amber.md', 'Use config/Orchid.yml', 'Look at docs/Brass.txt']:
        add(store,body)
    assert preview(0)['plannable']==0
    with c: c.execute("update memories set approval_state='operator_approved'")
    for limit in (0,1,2,4,10,-1,-8):
        plan = project_scope.backfill_plan(store,configured=names,limit=limit)
        counts = Counter(p for _,p,_ in plan)
        raw = preview(limit)
        assert raw==dict(project_scope.project_coverage(store),plannable=len(plan),projects=dict(counts)), (raw,plan)
        script = Path(os.environ['CORTEX_SRC'])/'scripts/project_backfill.py'
        report = subprocess.check_output([sys.executable,'-B',script,'--db',path,'--limit',str(limit),
            *[v for name in names for v in ('--project',name)]],env=dict(HOME=tmp,HERMES_HOME=tmp,PATH='',CORTEX_LIVE_DISCOVERY='0'),text=True,timeout=10)
        assert f"plannable: {raw['plannable']} (" in report
        assert [f'  {k}: {v}' for k,v in raw['projects'].items()]==[l for l in report.splitlines() if l.startswith('  ')]
    assert preview(0)['plannable']==4
    with c: c.execute("update memories set scope_json=? where content like '%Brass%'",(json.dumps(dict(channel='amber')),))
    assert preview(0)['plannable']==3
    with c: c.execute("update memory_recall_memberships set revoked_at=created_at")
    assert preview(0)['plannable']==0
    store.close()
    print('Seven project backfill windows, pinned script and scope, approval and revocation controls passed')
