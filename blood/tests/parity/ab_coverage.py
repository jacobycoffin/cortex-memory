"""Compare seed-7 ablation intervals separately from the paired release gate."""
import os,random,sqlite3,sys
from lifecycle import fixture,module,json,subprocess
from reader import ROOT,Path,read

with fixture() as (s,db,c):
    oracle=module('ab_policy')
    def native(left,right):
        p=subprocess.run([ROOT/'cortex-bin','--ab-coverage',left,right],text=True,capture_output=True,timeout=10,env={'PATH':''})
        assert p.returncode==0
        return json.loads(p.stdout)
    rng=random.Random(71)
    for n in [1,2,3,7,10,19,27,31,50,101]:
        a,b=[''.join(rng.choices('01',k=n)) for _ in range(2)]
        ref=oracle.compare(lambda name,i:(int((a if name=='baseline' else b)[i]),'',0),[(str(i),i) for i in range(n)],challenger='no_entity_anchor')
        got=native(a,b)
        assert got==dict(wins=ref.wins,losses=ref.losses,ties=ref.ties,mean_delta=ref.mean_delta,ci=[ref.ci_low,ref.ci_high],decisive=ref.decisive),(got,n)
    text='The telescope uses a brass mirror.'
    mid,fresh=s.add_memory(text,source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit',entities=['Orchid Hill'])
    assert fresh
    copy=db.parent/'without.db'
    target=sqlite3.connect(copy)
    c.backup(target)
    with target:target.execute("UPDATE memories SET entities_json='[]'")
    target.close()
    copy.chmod(0o600)
    path=db.parent/'cases.jsonl'
    for queries in [['brass mirror'],['Orchid Hill'],['Orchid Hill','brass mirror','nohitzzz','ORCHID HILL']]:
        path.write_text(''.join(json.dumps(dict(query=q,case_id=str(i),relevant_memory_ids=[mid]))+'\n' for i,q in enumerate(queries)))
        results=[]
        for store in (db,copy):
            hits=[]
            for q in queries:
                rows=read(store,'rank-seeds',q,6,700)
                context=text if any(row['id']==mid for row in rows) else ''
                covered,=read(store,'coverage-check',json.dumps([context,text]))
                hits.append(str(int(covered)))
            results.append(''.join(hits))
        got=native(*results)
        proc=subprocess.run([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/ab_recall.py','--db',db,'--set',path,'--json'],capture_output=True,text=True,timeout=20)
        ref=json.loads(proc.stdout)
        assert ref.pop('baseline')=='baseline' and ref.pop('challenger')=='no_entity_anchor'
        assert got==ref,(got,ref)
        assert proc.returncode==(1 if got['ci'][1]<0 else 2 if got['ci'][0]>0 else 0)
    print('Ten paired intervals and three actual synthetic baseline vs no-entity comparisons; no policy changes')
