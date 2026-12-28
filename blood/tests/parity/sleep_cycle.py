"""Offline Sleep operator path; compare repeated shadow, apply and conflict-aware undo."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add
from unittest.mock import patch
import contextlib, io, sys

with tempfile.TemporaryDirectory() as tmp:
    import os
    for key in ('CORTEX_SLEEP_ENDPOINT','CORTEX_SLEEP_MODEL','CORTEX_SLEEP_REFLECTION_TOKEN_BUDGET'):
        os.environ.pop(key,None)
    Store=isolate(tmp)
    from _cortex_bench_src import cli
    ref=Path(tmp)/'ref.db'; db=Path(tmp)/'native.db'
    store=Store(ref);native=Store(db); db.chmod(0o600)
    a,b,c=[add(store,t) for t in ['The fern needs shade outdoors.','Light the signal lamp at dusk.','The slate roof has copper trim.']]
    con=store._conn
    con.execute("update memories set updated_at='2000-01-01T00:00:00+00:00',importance=.1,confidence=.3 where id=?",(c,))
    for i in range(3):
        for uid in (a,b):
            con.execute("insert into usage_records(usage_id,task_id,session_id,memory_id,used,outcome,attribution,created_at) values(?,?,?,?,1,'helpful',.6,'2020-01-01')",(str(i)+uid,str(i),str(i%2),uid))
    con.execute("insert into episodes(session_id,user_content,assistant_content,created_at,content_hash) values('episode','Which fern needs shade outdoors?','The fern.','2020-01-01','fern')")
    con.execute("insert into edges values(?,?,'related',.4,1,'2001-01-01','2001-01-01')",(a,c))
    con.commit();con.backup(native._conn)
    def pair(*args,undo=None):
        stream=io.StringIO()
        py=['sleep-undo',undo[0]] if undo else args
        bl=['sleep-undo',undo[1]] if undo else args
        with patch.object(sys,'argv',['cortex','--db',str(ref),*py]),contextlib.redirect_stdout(stream):
            assert cli.main()==0
        want=json.loads(stream.getvalue())
        p=subprocess.run([ROOT/'cortex-bin','--db',db,*bl],env={'PATH':'','HOME':tmp},text=True,capture_output=True,timeout=12)
        assert p.returncode==0,(args,want)
        got=json.loads(p.stdout)
        ids=[]
        for obj,connection in ((want,con),(got,native._conn)):
            uid=obj.pop('run_id');ids.append(uid)
            row=connection.execute('select cutoff_at,status from sleep_runs where run_id=?',(uid,)).fetchone()
            if not undo: assert obj.pop('cutoff_at')==row[0] and row[1]==obj['status']
        assert want==got,(want,got)
        for sql in ('select id,state from memories order by id','select src_id,dst_id,witness_key,score from sleep_association_evidence order by witness_key',
                    'select kind,status,evidence_count,rationale from sleep_proposals order by kind,status',
                    'select source_signature,status from summary_candidates order by source_signature',
                    'select src_id,dst_id,relation,round(weight,6),evidence_count from edges order by src_id'):
            assert list(map(tuple,con.execute(sql)))==list(map(tuple,native._conn.execute(sql))),sql
        return ids
    # Malformed or transport-capable requests cannot consume replay evidence.
    before=list(native._conn.iterdump())
    for bad in [('--mode=apply',),('--min-association-witnesses=1',),('--max-episodes=5001',),('--decay-after-days=29',),('--min-episode-age-hours=0',),('--replay-threshold=0.01',),('--reflection-token-budget=100001',),('--reflection-token-budget=500','--reflection-endpoint=https://invalid.invalid','--reflection-model=none')]:
        p=subprocess.run([ROOT/'cortex-bin','--db',db,'sleep',*bad],env=dict(PATH='',HOME=tmp),capture_output=True,timeout=8)
        assert p.returncode==2 and not p.stdout
        assert before==list(native._conn.iterdump())
    for conn in (con,native._conn):
        conn.execute("insert into episodes(session_id,user_content,assistant_content,created_at,content_hash) values('second','Fern light signal','fern','2020-02-02','second')")
        conn.commit()
    run=pair('sleep','--mode=shadow','--apply','--max-episodes=1','--min-association-witnesses=4','--replay-threshold=1.0',
             '--decay-after-days=30000','--cold-after-days=30000','--archive-after-days=30000','--min-episode-age-hours=36',
             '--reflection-token-budget=100','--reflection-endpoint=','--reflection-api-key-env=UNSET','--reflection-model=local')
    assert native._conn.execute('select count(*) from summary_candidates').fetchone()[0] > 0
    for conn,key in zip((con,native._conn),run):
        row=conn.execute('select mode,episodes_scanned,association_proposals,edge_decay_proposals,lifecycle_candidates,reflection_token_budget,round((julianday(started_at)-julianday(cutoff_at))*24) from sleep_runs where run_id=?',(key,)).fetchone()
        assert tuple(row)==('shadow',1,0,0,0,100,36),tuple(row)
    pair('sleep','--reflection-token-budget','384')
    pair('sleep');pair('sleep')
    ids=pair('sleep','--apply','--mode=apply','--min-association-witnesses=2')
    assert native._conn.execute('select count(*) from edges').fetchone()[0]==2
    assert native._conn.execute('select count(*) from sleep_state_changes').fetchone()[0]==1
    for conn in (con,native._conn):
        conn.execute("update edges set weight=.6 where relation='related'");conn.commit()
    pair(undo=ids);pair(undo=ids)
    assert native._conn.execute("select status from sleep_runs where run_id=?",(ids[1],)).fetchone()[0]=='revert_partial'
    store.close();native.close()
    print('paired sleep shadow, session dedupe, lifecycle, co-use, apply and repeated undo passed')
