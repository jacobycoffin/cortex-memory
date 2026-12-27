"""Preference ordering and revival pressure, never an auto-applied policy."""
from lifecycle import fixture, add, module
from reader import read, Path
from datetime import datetime,timezone,timedelta
import sys
import subprocess
import os
import sqlite3

with fixture() as (s,db,c):
    ps,regret=module('preference_strength'),module('regret')
    os.environ.pop('CORTEX_REGRET_WINDOW_DAYS',None)
    script=Path(os.environ['CORTEX_SRC'])/'scripts/preference_strength.py'
    def check():
        for kind in ('semantic','SEMANTIC','episode','preference'):
            for mode in ('on','off'):
                os.environ['CORTEX_FORGET_REGRET']=mode
                expected=regret.describe(s,kind)
                assert read(db,'regret-'+mode,kind)==[expected],(kind,expected)
    before=c.serialize()
    empty=read(db,'preference-summary')
    check()
    assert before==c.serialize() and empty==[ps.report(s)]
    cases=['I usually prefer short examples.', 'I prefer short examples, usually.',
           'Usually a bit shorter, but this one matters.', 'I must not use long output. Never ever.',
           'Sometimes red, unless you prefer blue.', 'The format is mandatory.', 'Plain text.']
    for prefix in ('','Generally ','I prefer code, however ','Never '):
        for signal in ('always','cannot',"can't",'no exceptions','on no account','absolutely not','avoid',
                       'strongly prefer',"please don't",'preferred','if possible','often','a bit','nice to have',
                       'tends to','usually prefer','prefer but','sometimes','important to me','make sure'):
            cases.append(prefix+signal+' show examples.')
    before=c.serialize()
    for i,text in enumerate(cases):
        result=ps.classify(text)
        got,=read(db,'preference-check',text)
        assert got==dict(strength=result.strength,signals=list(result.signals),description=result.describe()),(text,got,result)
        if i<7:
            assert subprocess.check_output([sys.executable,'-B',script,text],text=True)==got['description']+'\n'
    assert before==c.serialize()
    for i,text in enumerate(cases[:7]):
        uid=add(s,f'The harbor uses chart number {i}.')
        ps.record(s,uid,text)
    now=datetime.now(timezone.utc)
    for i,state in enumerate(('archived','tombstoned','cold','active','suppressed')+('cold',)*9):
        with c:
            c.execute('INSERT INTO lifecycle_events(memory_id,from_state,to_state,created_at) VALUES(?,?,?,?)',
                      (uid,state,'active',(now-timedelta(days=200 if i==5 else 5)).isoformat()))
        if i in (0,2,5,13): check()
    assert read(db,'regret-on','semantic')[0]['factor']==3.0
    before=c.serialize()
    stats,=read(db,'preference-summary')
    assert stats==ps.report(s)
    other=db.parent/'other.db'
    target=sqlite3.connect(other)
    c.backup(target)
    target.close()
    out=subprocess.check_output([sys.executable,'-B',script,'--db',other],text=True)
    assert out==f"{stats['recorded']} recorded: {stats['hard']} hard, {stats['firm']} firm, {stats['soft']} soft\n"
    assert before==c.serialize()
    print(len(cases),'paired preference classifications, eight CLI checks, 40 revival reports and cap')
