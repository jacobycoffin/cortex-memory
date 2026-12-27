"""Disposable quota and triage comparisons. No sweep authority."""
from reader import Path, tempfile, isolate, read, subprocess
from dataclasses import asdict
from unittest.mock import patch
import os,sys

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'fiction.db'
    s=isolate(tmp)(db)
    db.chmod(0o600)
    from _cortex_bench_src import quota,triage
    c=s._conn
    source=Path(os.environ['CORTEX_SRC'])/'scripts'
    def oracle(name,*args):
        env=dict(HOME=tmp,HERMES_HOME=tmp,CORTEX_HOME=tmp,CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0',PATH='')
        return subprocess.check_output([sys.executable,'-B',source/name,'--db',db,*args],env=env,text=True,timeout=10)
    assert read(db,'quota-check')==[quota.check(s)]
    ids=[]
    for i in range(19):
        uid,fresh=s.add_memory(f'The brass lantern uses a cobalt lens number {i}.',source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')
        assert fresh
        ids.append(uid)
    with c:
        c.execute("update memories set created_at='2020-01-01',importance=0.4")
        c.execute("update memories set state='cold' where id=?",(ids[0],))
        c.execute("update memories set state='archived' where id in (?,?)",ids[1:3])
        c.execute("update memories set pinned=1 where id=?",(ids[3],))
        c.execute("update memories set retrieved_count=1 where id=?",(ids[4],))
        c.execute("update memories set kind='preference' where id=?",(ids[5],))
        c.execute("update memories set importance=0.75 where id=?",(ids[6],))
        c.execute("update memories set created_at=datetime('now') where id=?",(ids[7],))
        c.execute("update memories set importance=0.05 where id=?",(ids[8],))
    for cap in ('20','21','17','16','40','-1','0','invalid','6000'):
        with patch.dict(os.environ,CORTEX_MAX_ACTIVE_MEMORIES=cap):
            expected=quota.status(s)
            assert expected.active==17
            assert read(db,'quota',cap)==[asdict(expected)]
            assert read(db,'quota-check',cap)==[quota.check(s)],cap
            report=read(db,'quota-report',cap)
            assert report==[expected.describe()],(cap,report,expected.describe())
            if cap.isdigit():
                assert oracle('quota.py','--limit',cap).splitlines()==report+['report only - pass --sweep to tidy']
    def check():
        expected=[x['memory_id'] for x in triage.candidates(s,limit=25)]
        before=c.serialize()
        assert read(db,'triage')==expected and read(db,'triage','3')==expected[:3]
        assert before==c.serialize()
        return expected
    assert read(db,'triage','1')==[ids[8]]
    rows=check()
    assert set(rows)==set(ids[8:])
    assert triage.keep(s,[ids[8]])==1
    rows=check()
    assert ids[8] not in rows
    output=oracle('triage.py','--size','3')
    assert output.startswith(f'never-recalled queue: {len(rows)} memories (minimum age 14d)')
    assert read(db,'triage','3')==rows[:3]
    with c:
        c.execute('create table if not exists legal_holds(memory_id text,released_at text)')
        c.execute('insert into legal_holds(memory_id) values(?)',(rows[0],))
    assert rows[0] not in check()
    with c:
        c.execute("update memories set protected=1 where id=?",(rows[1],))
        c.execute("update memories set scope_json=json_object('channel','amber') where id=?",(rows[2],))
    assert not set(rows[:3]).intersection(read(db,'triage'))
    read(db,'triage','--apply',reject=True)
    s.close()
    print('9 quota bands/limits and report output; queue, kept, holds and private controls passed')
