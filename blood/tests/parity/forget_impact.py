"""Count visible matches only. No native envelope or destructive command."""
from datetime import datetime,timezone,timedelta
import os
import sqlite3
import sys
import re
from lifecycle import fixture,module,subprocess,call
from reader import Path,read

with fixture() as (s,db,c):
    os.environ.pop('CORTEX_FORGET_PREVIEW_MINUTES',None)
    fr,fe,fp=map(module,('forget_range','forget_entity','forget_preview'))
    clock=datetime(2024,2,29,12,tzinfo=timezone.utc)
    ids=[]
    for i,word in enumerate(('Amber','amber','Amberstone','blue-Amber','chart','ferry')):
        mid,created=s.add_memory(f'The harbor uses {word} chart number {i}.',source_type='benchmark',
            source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')
        assert created
        ids.append(mid)
        with c:
            c.execute('UPDATE memories SET observed_at=? WHERE id=?',((clock+timedelta(days=i-2)).isoformat(),mid))
    with c:
        c.execute("UPDATE memories SET entities_json=json_array('Amber') WHERE id=?",(ids[4],))
    assert s.add_edge(ids[0],ids[5],'related',evidence_type='manual',explanation='Synthetic edge')
    before=c.serialize()
    assert read(db,'preview-history',clock.isoformat())==[]
    for spec in ('2024-02','2024-02-29','2024-03','2024-02-29..2024-03-02','2023-12','2024-02-27..2024-02-27'):
        start,end=fr.parse_range(spec)
        found=fr.matches(s,start,end)
        assert read(db,'period-impact',spec)==[dict(start=start.isoformat(),end=end.isoformat(),
            matches=len(found),kinds=fr.summary(s,found))],spec
    for spec in ('2023-02-29','2024-13','2024-03-01..2024-02-29','2024-02-30','junk'):
        try: fr.parse_range(spec)
        except fr.RangeError: read(db,'period-impact',spec,reject=True)
        else: raise AssertionError(spec)
    for entity in ('Amber','amber','harbor','chart','Amberstone','blue-Amber','ferry','absent'):
        assert read(db,'entity-impact',entity)==[dict(matches=len(fe.matches(s,entity)))],entity
    assert read(db,'entity-impact','Amber')==[dict(matches=3)]
    assert before==c.serialize()
    for i in range(22):
        fp.record_envelope(s,ids[:i%5],'synthetic',at=clock-timedelta(minutes=i))
    before=c.serialize()
    for seconds in (0,1799,1800,1801,3600):
        now=clock+timedelta(seconds=seconds)
        expected=[{k:x[k] for k in ('previewed','applied','expired')} for x in fp.envelopes(s,at=now)]
        assert read(db,'preview-history',now.isoformat())==expected
    assert c.serialize()==before
    for name,flag,value,op in [('forget_range','--period','2024-02','period-impact'),('forget_entity','--entity','Amber','entity-impact'),('forget_preview','--history',None,'preview-history')]:
        other=db.parent/(name+'.db')
        with sqlite3.connect(other) as target:
            c.backup(target)
        target.close()
        script=Path(os.environ['CORTEX_SRC'])/'scripts'/(name+'.py')
        out=subprocess.check_output([sys.executable,'-B',script,'--db',other,flag,*([value] if value else [])],text=True)
        if value:
            count=read(db,op,value)[0]['matches']
            assert f'{count} memories would be tombstoned' in out
            with sqlite3.connect(other) as target:
                assert target.execute('SELECT count(*) FROM forget_previews').fetchone()[0]==23
            target.close()
        else:
            lines=re.findall(r'previewed\s+(\d+) applied\s+(\d+) EXPIRED',out)
            assert [(int(x),int(y)) for x,y in lines]==[(x['previewed'],x['applied']) for x in expected]
    assert before==c.serialize()
    with c:
        c.execute("UPDATE memories SET scope_json=json_object('channel','amber') WHERE id=?",(ids[0],))
    hidden=ids[0]
    python_entity=[m['memory_id'] for m in fe.matches(s,'Amber')]
    assert hidden in python_entity and len(python_entity)==3
    visible_entity=[uid for uid in python_entity if uid!=hidden]
    assert set(visible_entity)=={ids[1],ids[4]}
    assert read(db,'entity-impact','Amber')==[dict(matches=len(visible_entity))]
    start,end=fr.parse_range('2024-02-27')
    assert [m['memory_id'] for m in fr.matches(s,start,end)]==[hidden]
    assert read(db,'period-impact','2024-02-27')==[dict(start=start.isoformat(),end=end.isoformat(),matches=0,kinds={})]
    start,end=fr.parse_range('2024-02')
    python_range=fr.matches(s,start,end)
    assert hidden in [m['memory_id'] for m in python_range]
    visible_range=[m for m in python_range if m['memory_id']!=hidden]
    assert len(visible_range)==2
    assert read(db,'period-impact','2024-02')==[dict(start=start.isoformat(),end=end.isoformat(),
        matches=len(visible_range),kinds=fr.summary(s,visible_range))]
    # Structured entities_json matches obey the same channel visibility fence.
    with c:
        c.execute("UPDATE memories SET scope_json=json_object('channel','blue') WHERE id=?",(ids[4],))
    assert read(db,'entity-impact','Amber')==[dict(matches=1)]
    start,end=fr.parse_range('2024-03-02')
    assert hidden not in [m['memory_id'] for m in fr.matches(s,start,end)]
    assert read(db,'period-impact','2024-03-02')==[dict(start=start.isoformat(),end=end.isoformat(),matches=0,kinds={})]
    with c:
        c.execute("UPDATE memories SET scope_json='{}' WHERE id=?",(ids[4],))
    # Native previews use the same fence: no hidden channel ID in returned IDs.
    preview=db.parent/'forget-preview.db'
    with sqlite3.connect(preview) as target:
        c.backup(target)
    target.close()
    preview.chmod(0o600)
    found,=call(preview,'forget-entity','Amber')
    assert set(found['ids'])=={ids[1],ids[4]}
    empty,=call(preview,'forget-period','2024-02-27')
    assert empty['ids']==[]
    feb,=call(preview,'forget-period','2024-02')
    assert set(feb['ids'])=={ids[1],ids[2]}
    # Pinned Python scripts ignore scope and persist envelopes including the hidden row.
    # Keep those leaks in disposable copies; native diagnostics remain read-only.
    baseline=c.serialize()
    for name,flag,value,leaked in [('forget_entity','--entity','Amber',3),
                                   ('forget_range','--period','2024-02-27',1)]:
        other=db.parent/('restricted-'+name+'.db')
        with sqlite3.connect(other) as target:
            c.backup(target)
        target.close()
        script=Path(os.environ['CORTEX_SRC'])/'scripts'/(name+'.py')
        out=subprocess.check_output([sys.executable,'-B',script,'--db',other,flag,value],text=True)
        assert f'{leaked} memories would be tombstoned' in out
        assert read(db,('entity-impact' if name=='forget_entity' else 'period-impact'),value)[0]['matches']==leaked-1
        with sqlite3.connect(other) as target:
            assert target.execute('SELECT count(*) FROM forget_previews').fetchone()[0]==23
        target.close()
    assert baseline==c.serialize()
    print('Six date ranges, five refusals, eight entities, five expiry clocks, five script counts; '
          'channel-restricted rows withheld from native counts, kinds and previews')
