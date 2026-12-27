"""Policy ablations and counterfactuals: aggregate-only shadow replay."""
from lifecycle import fixture,module,json,subprocess
from reader import read,Path
import os,sqlite3,sys,random

with fixture() as (s,db,c):
    shadow,cf=module('shadow_rank'),module('counterfactuals')
    def check(scripts=False):
        before=c.serialize()
        got=read(db,'shadow-counts')
        preview=read(db,'counterfactual-preview')[0]
        summary=read(db,'counterfactual-counts')[0]
        assert before==c.serialize()
        assert summary=={k:v for k,v in cf.report(s).items() if k!='note'}
        traces=s.memory_traces(limit=200)
        groups=[cf.pairs_for(trace) for trace in traces]
        gaps=[abs(p.score_gap) for group in groups for p in group]
        assert preview==dict(traces=len(traces),paired=len(gaps),skipped_no_rejections=groups.count([]),mean_gap=round(sum(gaps)/(len(gaps) or 1),6)),preview
        expected=shadow.report(s)['policies']
        keys=('policy','traces','compared','changed','top1_changed','touched')
        assert got==[{k:x[k] for k in keys} for x in expected],(got,expected)
        if scripts:
            other=db.parent/'copy.db'
            target=sqlite3.connect(other)
            c.backup(target)
            target.close()
            def run(name):
                return subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts'/(name+'.py'),'--db',other],text=True,timeout=15).splitlines()
            assert run('counterfactuals')==['{pairs} pair(s) across {traces} trace(s); mean gap {mean_gap:.4f}'.format(**summary)]
            assert run('shadow_rank')==[f'{len(traces)} trace(s) replayed']+['  '+x['sentence'] for x in expected]
    check(True)
    rand=random.Random(412)
    for i in range(211):
        key=f't{i:04d}'
        rows=[dict(memory_id=f'm{n}',rank=rand.randrange(5),score=rand.randrange(8)/8,selected=n<i%5,
                   components={term:rand.randrange(-1,4)/8 for term in shadow.COMPONENTS.values()}) for n in range(i%12)]
        if i==7:
            rows=[dict(memory_id='repeated',rank=rank,score=rank,selected=True) for rank in (1,2)]
        rand.shuffle(rows)
        chosen=[x['memory_id'] for x in rows if x['selected']]
        rejected=[x['memory_id'] for x in rows if not x['selected']]+['missing']
        with c:
            c.execute("""INSERT INTO memory_traces(trace_id,task_id,goal,context_summary,task_type,recall_mode,retrieval_reason,
                         created_at,updated_at,candidate_memories_json,selected_memory_ids_json,rejected_memory_ids_json)
                         VALUES(?,?,'hidden','','','','',?,?,?,?,?)""",(key,key,key,key,*map(json.dumps,(rows,chosen,rejected))))
        if i in (1,2,6,12,199,210):check()
    result=cf.record(s)
    assert result.paired>0 and result.traces==200
    check(True)
    assert cf.record(s).paired==result.paired
    check()
    assert read(db,'counterfactual-counts')[0]['pairs']==result.paired
    read(db,'shadow-counts','extra',reject=True)
    print('Five shadow policies on 211 traces, 200-trace cap, script summaries and',result.paired,'nearest alternative pairs')
