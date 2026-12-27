"""Typed relation proposals and association feedback, never infer an approval."""
from lifecycle import fixture,module,json,subprocess
from reader import Path,read
import sqlite3
import os
import sys

with fixture() as (s,db,c):
    rel,assoc,episode=map(module,('relationship_edges','assoc_feedback','episode_facts'))
    before=c.serialize()
    empty=read(db,'relations-report')
    assert read(db,'association-report')==[dict(judgements=0,related=0,unrelated=0)]
    assert read(db,'episode-support')==[episode.report(s)]
    assert before==c.serialize() and empty==[rel.report(s)]
    names=('Atlas','North Pier','Chart','Beacon')
    ids=[]
    for name in names:
        mid,fresh=s.add_memory(f'The project requires the {name} record.',source_type='benchmark',
            source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')
        assert fresh
        ids.append(mid)
        with c: c.execute('UPDATE memories SET entities_json=? WHERE id=?',(json.dumps([name]),mid))
    cases=['Atlas owns Beacon and Chart runs on North Pier','Atlas owns Atlas','Atlas appears near Chart',
           'Unknown manages Beacon','Atlas and Chart','No entity here']
    for category,verbs in rel.VERBS.items():
        cases.extend('Atlas '+verb+' North Pier' for verb in verbs)
        assert rel.link(s,'Atlas','Beacon',category,evidence='synthetic')['linked']
    rel.close(s,'Atlas','Beacon','owns')
    before=c.serialize()
    for text in cases:
        expected=[x['sentence'] for x in rel.propose(s,text)]
        actual=read(db,'relation-proposals',text)
        assert actual==expected,(text,actual,expected)
    assert read(db,'relations-report')==[rel.report(s)]
    for text in ('not related','related','same topic','were related but are now unrelated',
                 'disconnected','something else','no relation','connected','separate things'):
        assert read(db,'association-polarity',text)==[assoc.polarity(text)]
    assert c.serialize()==before
    for i,polarity in enumerate(('related','unrelated')):
        assert assoc.apply(s,ids[i],ids[i+1],polarity).ok
    summary=assoc.report(s)
    summary.pop('enforced_by_co_retrieval')
    assert read(db,'association-report')==[summary]
    with c:
        c.execute("UPDATE memories SET scope_json=json_object('channel','amber') WHERE id=?",(ids[0],))
    assert not read(db,'relation-proposals','Atlas owns Beacon')
    other=db.parent/'script.db'
    target=sqlite3.connect(other)
    c.backup(target)
    target.close()
    def script(name):
        return subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts'/(name+'.py'),'--db',other],text=True).splitlines()
    assert script('assoc_feedback')[0]=='2 judgements: 1 related, 1 unrelated'
    assert script('relationship_edges')[0]=='7 relation(s), 6 open'
    def check():
        before=c.serialize()
        expected=episode.report(s)
        got,=read(db,'episode-support')
        assert got==expected,(got,expected)
        assert before==c.serialize()
        return got
    n=0
    for text,sessions in [('A blue lantern lights the harbor.',('a','a','b')),
                         ('Turn lights on at sunset.',('a','a','a')),
                         ('The project uses yellow crates.',('a','b','c','d')),
                         ('Reply with exactly three words.',('a','b','c')),
                         ('Which map shows the town?',('a','b','c')),
                         ('Too short.',('a',)),('A single trace remains.',('a',))]:
        for session in sessions:
            n+=1
            with c:
                c.execute("INSERT INTO episodes(session_id,user_content,assistant_content,created_at,content_hash) VALUES(?,?,'','2025-01-01',?)",(session,text,str(n)))
        check()
    assert check()['eligible']==1
    s.add_memory('A blue lantern lights the harbor.',source_type='episode_promotion',storage_policy='explicit')
    assert check()['eligible']==0
    print(len(cases),'paired typed proposals, two relationship reports, nine polarity decisions, episode groups from empty to promoted')
