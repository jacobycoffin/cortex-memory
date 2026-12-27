"""Compare aggregate source drift, never return source or summary bodies."""
import os
import sqlite3
import sys
from lifecycle import fixture,module,add,json,subprocess
from reader import Path,read

with fixture() as (s,db,c):
    facts,metadata,summaries,regen=map(module,('derived_facts','derived_metadata','summaries','summary_regen'))
    def compare():
        expected=[facts.report(s),metadata.report(s),summaries.report(s)]
        before=c.serialize()
        for op,want in zip(('derived-summary','metadata-summary','summary-status'),expected,strict=True):
            got,=read(db,op)
            assert got==want,(op,got,want)
        for cap in (0,1,2,50,999):
            plan=regen.plan(s,limit=cap)
            want=dict(considered=plan.considered,stale=len(plan.stale),current=len(plan.current),
                      uncited=plan.skips.get('no cited sources',0),retired=sum(len(x.retired) for x in plan.items),
                      changed=sum(len(x.changed) for x in plan.items))
            assert read(db,'summary-drift',str(cap))==[want],want
        assert before==c.serialize()
        return expected
    compare()
    docs=['The harbor bridge uses blue lanterns.', 'The ferry crosses the harbor at sunset.',
          'The new ferry schedule uses the silver chart.']
    a,b,winner=[add(s,text) for text in docs]
    source=metadata.snapshot(s.get_memory(a))
    for field in (*metadata.AUTHORITATIVE_FIELDS,*metadata.DERIVED_FIELDS):
        other=dict(source,**{field:'alternate'})
        assert read(db,'metadata-changes',json.dumps([source,other]))==metadata.changed(source,other)
    inference=facts.derive(s,'The ferry uses blue lanterns at sunset.',[a,b])
    summary=summaries.create(s,[a,b],'The harbor uses blue lanterns and the ferry crosses at sunset.')
    assert inference['created'] and summary['created'],(inference,summary)
    with c:
        for i in range(3):
            c.execute("INSERT INTO summary_candidates(candidate_id,source_signature,title,summary_text,created_at) VALUES(?,?,'fixture','fixture',?)",(str(i),str(i),f'2025-01-0{i+1}'))
            c.execute("INSERT INTO summary_candidate_claims VALUES(?,0,'fixture')",(str(i),))
        for i,mid,text in [('1',a,docs[0]),('2',a,docs[0]),('2',b,docs[1])]:
            c.execute('INSERT INTO summary_candidate_sources VALUES(?,0,?,?)',(i,mid,text))
    assert compare()[0]['dirty']==0
    with c:
        c.execute("UPDATE memories SET updated_at='2026-01-01' WHERE id=?",(a,))
    assert compare()[0]['dirty']==0
    with c:
        c.execute("UPDATE memories SET content='The harbor uses green lanterns.',content_hash='new-hash' WHERE id=?",(a,))
        c.execute("UPDATE memories SET state='archived' WHERE id=?",(b,))
        c.execute('UPDATE memories SET supersedes_id=? WHERE id=?',(b,winner))
    derived,meta,summary=compare()
    assert derived['dirty']==2 and summary['stale']==1
    assert read(db,'summary-drift','50')[0]==dict(considered=3,stale=2,current=0,uncited=1,retired=1,changed=2)
    with c:
        c.execute("UPDATE memories SET state='suppressed' WHERE id=?",(b,))
        c.execute('DELETE FROM derived_snapshots WHERE derived_id=?',(inference['memory_id'],))
    derived,meta,summary=compare()
    assert derived['reasons']['no snapshot of the sources']==1
    copy=db.parent/'other.db'
    target=sqlite3.connect(copy)
    c.backup(target)
    target.close()
    def script(name):
        return subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts'/(name+'.py'),'--db',copy],text=True).splitlines()
    assert script('summaries')==[f"{summary['summaries']} summary(ies), {summary['stale']} stale"]
    assert script('derived_metadata')==[f"{meta['memories']} memories, {meta['derived_rows']} derived rows",
        'regenerable: '+', '.join(meta['derived_fields']), 'immutable:   '+', '.join(meta['authoritative_fields'])]
    assert script('derived_facts')==[f"{derived['derived']} inference(s): {derived['dirty']} dirty, {derived['clean']} clean",
        *[f'  {k:<10} {v}' for k,v in sorted(derived['reasons'].items())]]
    print('15 metadata changes, five derived/summary states, 25 regeneration plans and three script reports')
