"""Paired aggregate ledger reports. No application, reversion or disclosure."""
import ast
import os
import sqlite3
import sys
from lifecycle import fixture,module,add,subprocess
from reader import read,Path

with fixture() as (s,db,c):
    correction,undo,lessons,coverage,disputes=map(module,('self_correction','undo_learned','outcome_lessons','correction_memory','contradiction_cluster'))
    def check(scripts=False):
        before=c.serialize()
        h,u,l,v,d=[read(db,key)[0] for key in ('correction-history','learned-counts','lesson-counts','correction-coverage','dispute-counts')]
        assert before==c.serialize()
        assert h==correction.report(s)
        learned=undo.report(s)
        assert u=={k:learned[k] for k in ('steps','undone','undoable')}
        report=lessons.report(s)
        assert l==dict(lessons=report['lessons'],open=report['open'],outcomes_recorded=report['outcomes_recorded'],failing=len(lessons.failing(s)))
        found=coverage.coverage(s)
        assert v=={k:getattr(found,k) for k in ('total','corrections','supersessions','retired')}
        stats=disputes.stats(s)
        del stats['note']
        assert d==stats,(d,stats)
        if scripts:
            other=db.parent/'oracle.db'
            target=sqlite3.connect(other)
            c.backup(target)
            target.close()
            def run(name):
                return subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts'/(name+'.py'),'--db',other],text=True,timeout=15).splitlines()
            assert ast.literal_eval(run('self_correction')[0])==h
            assert run('undo_learned')[0]=='{steps} steps recorded, {undoable} undoable, {undone} already undone'.format(**u)
            assert run('outcome_lessons')[-1]=='{lessons} lesson(s), {open} open, {outcomes_recorded} outcome(s) recorded'.format(**l)
            assert run('contradiction_cluster')[-1]=='{pairs_open} open pair(s) in {clusters} review item(s); largest {largest}, collapsed {collapsed}'.format(**d)
    check(True)
    module('dispute')._ensure(s)
    module('outcomes')._ensure(s)
    ids=[add(s,'The station uses '+x+' markers.') for x in ('blue','red','yellow')]
    with c:
        c.execute("UPDATE memories SET source_category='USER_CORRECTION',supersedes_id=? WHERE id=?",(ids[0],ids[1]))
        c.execute("UPDATE memories SET valid_to='2025-01-01' WHERE id=?",(ids[0],))
        c.execute("UPDATE memories SET state='archived',valid_to='2024' WHERE id=?",(ids[2],))
        for i in range(1002):
            stamp=f'2025-{i:04d}'
            c.execute("INSERT INTO self_corrections VALUES(?, 'x',?,'hidden','marker',?,?)",(str(i), 'old' if i%3 else '',stamp,stamp if i%5 else None))
            if i<102:
                c.execute("INSERT INTO learned_changes(run_id,module,created_at,undone_at) VALUES(?,'hidden',?,?)",(str(i),stamp,stamp if i%3 else ''))
        for i,state in enumerate(('open','corrected','open','situational')):
            c.execute("INSERT INTO outcome_lessons(lesson_id,memory_id,state,created_at) VALUES(?,?,?,'2025')",(str(i),str(i),state))
        for i,(bad,good) in enumerate([(2,2),(2,3),(1,0),(3,1)]):
            for j in range(bad+good):
                c.execute("INSERT INTO memory_outcomes VALUES(?,?,?,'hidden','2025')",(str(i),str(j),'failure' if j<bad else 'success'))
    check()
    for left,right,winner in [('a','b',None),('c','d',''),('b','c',None),('a','c',None),('c','a',None),('e','f','e'),('d','e',None),('x','x',None)]:
        with c: c.execute("INSERT INTO disputes VALUES(?,?,'hidden','2025',NULL,?)",(left,right,winner))
        check()
    with c: c.execute("UPDATE disputes SET winner_id=left_id WHERE left_id IN ('a','c')")
    check(True)
    with c:
        for i in range(55):
            c.executemany("INSERT INTO memory_outcomes VALUES(?,?,?,'','2025')",[(f'bad{i}',str(j),'failure' if j<4 else 'success') for j in range(9)])
    check()
    assert read(db,'lesson-counts')[0]['failing']==0
    read(db,'dispute-counts','x',reject=True)
    print('Paired correction coverage, bounded histories, lesson cutoff and dispute components; eight script summaries')
