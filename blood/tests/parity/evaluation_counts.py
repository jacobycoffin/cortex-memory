"""Pinned synthetic task labels and read-only observation counters."""
from lifecycle import fixture,module,add,json,subprocess
from reader import read,Path
import os,runpy,sys

with fixture() as (s,db,c):
    root=Path(os.environ['CORTEX_SRC'])
    scripts=root/'scripts'
    probe=runpy.run_path(str(scripts/'_probe_eval.py'))
    valid=runpy.run_path(str(scripts/'validity_probe.py'))
    cost=runpy.run_path(str(scripts/'cost_per_turn.py'))
    before=c.serialize()
    for base,warm in [(0,0),(5,1),(15,25)]:
        for count in (1,3,27):
            assert read(db,'preload-cpu',json.dumps([base,warm,count]))==[probe['added_cpu'](base,warm,count)]
    read(db,'preload-cpu','[0,0,0]',reject=True)
    classify=module('task_class').classify
    labels=root/'evalsets/task-class-v1.jsonl'
    cases=[json.loads(line) for line in labels.read_text().splitlines() if line.strip()]
    correct=0
    diffs=[]
    for case in cases:
        query=case['query']
        label,=read(db,'task-label',query)
        expected=classify(query).task_type
        if label!=expected:diffs.append((query,label,expected))
        correct+=label==case['task_type']
    assert not diffs,diffs
    p=subprocess.run([sys.executable,'-B',scripts/'task_class_eval.py','--set',labels],capture_output=True,text=True,timeout=15)
    assert p.returncode==int(correct!=len(cases)) and p.stdout.startswith(f'scored: {correct}/{len(cases)} correct'),(p.stderr,p.stdout)
    assert before==c.serialize()
    def check():
        before=c.serialize()
        assert read(db,'counter-separation')==[valid['counter_separation'](c)]
        got,=read(db,'turn-cost')
        expected=cost['collect'](c,None)
        assert got==expected,(got,expected)
        assert before==c.serialize()
    check()
    add(s,'The antenna uses a shielded cable.')
    with c:
        c.execute('UPDATE memories SET retrieved_count=7,selected_count=7,injected_count=7,used_count=2')
        c.execute("INSERT INTO review_copilot_interpretations(item_key,operator_text,response_mode,provider,model,created_at,input_tokens,output_tokens) VALUES('item','hidden','clarify','offline','none','2025',110,17)")
    check()
    with c:c.execute('UPDATE memories SET injected_count=1')
    for i in range(1,42):
        with c:
            c.execute("""INSERT INTO recall_runs(task_id,session_id,mode,requested_limit,token_budget,created_at,estimated_tokens,rendered_tokens,abstained,candidate_count,selected_count)
                VALUES(?,?,'test',6,700,?,?,?,?,4,2)""",(str(i),str(i%5),f'2025-{i:02d}',2*i,i if i>20 else 0,i%2))
        if i in (1,2,3,5,10,19,20,21,30,40,41):check()
    with c:c.execute("DELETE FROM recall_runs WHERE task_id='41' OR cast(task_id AS INTEGER)>20")
    for j in range(1,20,2):
        with c:c.execute("UPDATE recall_runs SET estimated_tokens=CASE WHEN task_id='1' THEN ? ELSE 0 END,candidate_count=CASE WHEN task_id='1' THEN ? ELSE 0 END,selected_count=CASE WHEN task_id='1' THEN ? ELSE 0 END",(j,j+20,j))
        check()
    print('Paired task labels:',correct,'correct of',len(cases),'; signed CPU, collapsed counters, estimated and rendered token basis')
