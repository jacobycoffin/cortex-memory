"""Offline viewer arithmetic, no remote callback or mutation."""
from lifecycle import fixture,module,add,json,subprocess
from reader import Path,read
from types import SimpleNamespace
import os,sys

with fixture() as (s,db,c):
    accessibility,controls,explain=map(module,('accessibility','telegram_controls','recall_explain'))
    before=c.serialize()
    for fg,bg in [('#eff4ed','#121918'),('#adccbd','#20302c'),('#777','#fff'),('#000','#FFF'),('#bbb','#ddd'),('unset','#fff'),('#fff','#abcd')]:
        for px,bold in [(16,False),(18.65,True),(18.66,True),(23.99,False),(24,False)]:
            expected=accessibility.contrast_verdict(fg,bg,font_px=px,bold=bold)
            del expected['detail']
            got,=read(db,'contrast-check',json.dumps([fg,bg,px,bold]))
            assert got==expected,(fg,bg,got,expected)
    assert read(db,'prefix-coverage')==[controls.coverage(s)]
    assert before==c.serialize()
    mid=add(s,'The marker glows amber.')
    assert read(db,'prefix-coverage')==[controls.coverage(s)]
    with c:
        row=dict(c.execute('SELECT * FROM memories WHERE id=?',(mid,)).fetchone())
        row.update(id=mid[:10]+'second',content='The second marker glows purple.',content_hash='different')
        c.execute('INSERT INTO memories('+','.join(row)+') VALUES ('+','.join('?' for _ in row)+')',tuple(row.values()))
    assert read(db,'prefix-coverage')==[controls.coverage(s)] and controls.coverage(s)['collisions']==1
    with c:
        for i in range(2):
            results=[SimpleNamespace(memory={'id':mid},score=n/10,components=dict(hidden=-0.8,filter=0.2,penalty=-0.2,word=n/10,extra=0.03,age=0.001,shadow_score=1)) for n in range(1,i+3)]
            assert explain.record_breakdown(s,f'task-{i}',results)==len(results)
        c.execute("UPDATE recall_score_breakdown SET created_at='2024-10-01' WHERE task_id='task-0'")
    before=c.serialize()
    for task in ('','task-0','task-1'):
        cmd=[sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/explain_recall.py','--db',db,'--json']
        if task:cmd+=['--task-id',task]
        expected=json.loads(subprocess.check_output(cmd,text=True,timeout=15))
        numeric=[dict(rank=row['rank'],score=row['score'],factors=sorted(row['components'].values(),key=lambda v:-abs(v))[:5]) for row in expected]
        assert read(db,'rank-factors',task)==numeric
    assert before==c.serialize()
    print('35 contrast checks, prefix collision, latest and named recall factor order; no raw keys')
