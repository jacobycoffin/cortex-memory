"""Offline Sleep operator path; compare repeated shadow, apply and conflict-aware undo."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add
from unittest.mock import patch
import contextlib, io, os, sys

PROPOSALS_SQL = (
    'select kind,src_id,dst_id,status,round(score,9),evidence_count,rationale,details_json '
    'from sleep_proposals order by kind,src_id,dst_id,rationale'
)
SUMMARIES_SQL = 'select source_signature,title,summary_text,status from summary_candidates order by source_signature'
CLAIMS_SQL = (
    'select c.source_signature,cl.ordinal,cl.claim_text from summary_candidate_claims cl '
    'join summary_candidates c using(candidate_id) order by c.source_signature,cl.ordinal'
)
SOURCES_SQL = (
    'select c.source_signature,s.claim_ordinal,s.memory_id,s.excerpt from summary_candidate_sources s '
    'join summary_candidates c using(candidate_id) order by c.source_signature,s.claim_ordinal'
)


def table_rows(conn, sql, decode=()):
    rows = []
    for row in conn.execute(sql):
        values = list(row)
        for index in decode:
            values[index] = json.loads(values[index])
        rows.append(tuple(values))
    return rows


def compare_state(con, native):
    for sql, label, decode in (
        (PROPOSALS_SQL, 'sleep_proposals', (7,)),
        (SUMMARIES_SQL, 'summary_candidates', ()),
        (CLAIMS_SQL, 'summary_candidate_claims', ()),
        (SOURCES_SQL, 'summary_candidate_sources', ()),
    ):
        assert table_rows(con, sql, decode) == table_rows(native._conn, sql, decode), label
    for sql in (
        'select id,state from memories order by id',
        'select src_id,dst_id,witness_key,score from sleep_association_evidence order by witness_key',
        'select src_id,dst_id,relation,round(weight,6),evidence_count from edges order by src_id,dst_id,relation',
    ):
        assert list(map(tuple, con.execute(sql))) == list(map(tuple, native._conn.execute(sql))), sql


def run_pair(cli, con, native, ref, db, tmp, *args):
    stream = io.StringIO()
    with patch.object(sys, 'argv', ['cortex', '--db', str(ref), *args]), contextlib.redirect_stdout(stream):
        assert cli.main() == 0
    want = json.loads(stream.getvalue())
    p = subprocess.run([ROOT / 'cortex-bin', '--db', db, *args],
                       env={'PATH': '', 'HOME': tmp}, text=True, capture_output=True, timeout=12)
    assert p.returncode == 0, (args, want, p.returncode, p.stderr)
    got = json.loads(p.stdout)
    for obj, connection in ((want, con), (got, native._conn)):
        uid = obj.pop('run_id')
        row = connection.execute('select cutoff_at,status from sleep_runs where run_id=?', (uid,)).fetchone()
        assert obj.pop('cutoff_at') == row[0] and row[1] == obj['status']
    assert want == got, (want, got)
    compare_state(con, native)
    return want


with tempfile.TemporaryDirectory() as tmp:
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
        compare_state(con,native)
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

with tempfile.TemporaryDirectory() as tmp:
    for key in ('CORTEX_SLEEP_ENDPOINT','CORTEX_SLEEP_MODEL','CORTEX_SLEEP_REFLECTION_TOKEN_BUDGET'):
        os.environ.pop(key,None)
    Store=isolate(tmp)
    from _cortex_bench_src import cli
    ref=Path(tmp)/'ref.db'; db=Path(tmp)/'native.db'
    store=Store(ref); native=Store(db); db.chmod(0o600)
    a,b,c,d=[add(store,t) for t in [
        'The lantern uses a copper wick in the shed.',
        'The harbor gate closes at dusk.',
        'This ambiguous note mentions the lantern.',
        'The slate roof has copper trim.']]
    con=store._conn
    con.execute("update memories set context_mode='context_dependent',metadata_completeness=.4,scope_json='{}',entities_json='',source_context='',preconditions_json='' where id=?",(a,))
    con.execute("update memories set context_mode='context_dependent',metadata_completeness=.2,scope_json='{}',entities_json='[\"lantern\"]',source_context='shed',preconditions_json='{}' where id=?",(b,))
    con.execute("update memories set context_mode='standalone',metadata_completeness=1.0,scope_json='{}',entities_json='',source_context=' \t ',preconditions_json='{}' where id=?",(c,))
    con.execute("update memories set context_mode='standalone',metadata_completeness=1.0,scope_json='{}',entities_json='',source_context='shed',preconditions_json='{}' where id=?",(d,))
    con.commit(); con.backup(native._conn)
    report=run_pair(cli,con,native,ref,db,tmp,'sleep')
    assert report['context_review_candidates']==3,report
    details={row[0]:json.loads(row[1]) for row in con.execute("select src_id,details_json from sleep_proposals where kind='context_review'")}
    assert details[a]=={'automatic_rewrite':False,'missing':['scope','entities','source context','preconditions']},details[a]
    assert details[b]=={'automatic_rewrite':False,'missing':['scope','preconditions']},details[b]
    assert details[c]=={'automatic_rewrite':False,'missing':['scope','entities','source context','preconditions']},details[c]
    assert d not in details
    assert run_pair(cli,con,native,ref,db,tmp,'sleep')['context_review_candidates']==0
    store.close(); native.close()
    print('paired context review missing metadata, empty field defaults and whitespace trim passed')

with tempfile.TemporaryDirectory() as tmp:
    for key in ('CORTEX_SLEEP_ENDPOINT','CORTEX_SLEEP_MODEL','CORTEX_SLEEP_REFLECTION_TOKEN_BUDGET'):
        os.environ.pop(key,None)
    Store=isolate(tmp)
    from _cortex_bench_src import cli
    ref=Path(tmp)/'ref.db'; db=Path(tmp)/'native.db'
    store=Store(ref); native=Store(db); db.chmod(0o600)
    con=store._conn
    for g in range(52):
        for v in ('alpha','beta'):
            uid=add(store,f'Beacon group {g} registers value {v}.')
            con.execute("update memories set subject=?,predicate='beacon_code',object_value=? where id=?",(f'group-{g}',v,uid))
    for v in range(4):
        uid=add(store,f'Beacon calibration group records value {v}.')
        con.execute("update memories set subject='group-100',predicate='beacon_code',object_value=? where id=?",(f'cal-{v}',uid))
    con.commit(); con.backup(native._conn)
    report=run_pair(cli,con,native,ref,db,tmp,'sleep')
    assert report['interference_proposals']==55,report
    store.close(); native.close()
    print('paired interference group priority and fifty-group bound passed')

with tempfile.TemporaryDirectory() as tmp:
    for key in ('CORTEX_SLEEP_ENDPOINT','CORTEX_SLEEP_MODEL','CORTEX_SLEEP_REFLECTION_TOKEN_BUDGET'):
        os.environ.pop(key,None)
    Store=isolate(tmp)
    from _cortex_bench_src import cli
    ref=Path(tmp)/'ref.db'; db=Path(tmp)/'native.db'
    store=Store(ref); native=Store(db); db.chmod(0o600)
    con=store._conn
    for group,count in enumerate((10,9,8,7)):
        for v in range(count):
            uid=add(store,f'Calibration beacon {group} records reading {v}.')
            con.execute("update memories set subject=?,predicate='beacon_code',object_value=?,confidence=? where id=?",
                        (f'beacon-{group}',f'value-{v}',.5+.01*v,uid))
    con.commit(); con.backup(native._conn)
    report=run_pair(cli,con,native,ref,db,tmp,'sleep')
    assert report['interference_proposals']==100,report
    store.close(); native.close()
    print('paired interference top-eight claims, ordered groups and hundred-proposal cap passed')

with tempfile.TemporaryDirectory() as tmp:
    for key in ('CORTEX_SLEEP_ENDPOINT','CORTEX_SLEEP_MODEL','CORTEX_SLEEP_REFLECTION_TOKEN_BUDGET'):
        os.environ.pop(key,None)
    Store=isolate(tmp)
    from _cortex_bench_src import cli
    ref=Path(tmp)/'ref.db'; db=Path(tmp)/'native.db'
    store=Store(ref); native=Store(db); db.chmod(0o600)
    a,b,c,d,e,f=[add(store,t) for t in [
        'Lantern solar cell powers the shed.',
        'Lantern battery stores energy.',
        'Roof slate trim is copper.',
        'Glass lens focuses the beam.',
        'The copper gate needs a hinge.',
        'The blue lantern hangs near the pier.']]
    con=store._conn
    con.execute("update memories set subject='   ',predicate='power',object_value=' solar   cell ' where id=?",(a,))
    con.execute("update memories set subject='Topic',predicate='power',object_value='battery' where id=?",(b,))
    con.execute("update memories set subject='topic',predicate='power_source',object_value='  CELL ' where id=?",(c,))
    con.execute("update memories set subject=' TOPIC ',predicate='power_source',object_value='cell' where id=?",(d,))
    con.execute("update memories set content='  The   copper   gate\nneeds\ta hinge.  ',subject=NULL,predicate=NULL,object_value=NULL where id=?",(e,))
    con.execute("update memories set subject=NULL,predicate=NULL,object_value=NULL where id=?",(f,))
    con.execute("insert into edges values(?,?,'related',.5,2,'2000-01-01','2001-01-01')",(a,b))
    con.execute("insert into edges values(?,?,'supports',.5,1,'2000-01-01','2001-01-01')",(c,d))
    con.execute("insert into edges values(?,?,'co_used',.4,1,'2000-01-01','2001-01-01')",(e,f))
    con.commit(); con.backup(native._conn)
    report=run_pair(cli,con,native,ref,db,tmp,'sleep')
    assert report['summary_candidates']==2,report
    titles=[row[0] for row in con.execute('select title from summary_candidates order by title')]
    assert titles==['Evidence bundle · co used','Evidence bundle · related'],titles
    assert [row[0] for row in con.execute("select excerpt from summary_candidate_sources where memory_id=?",(e,))]==[
        'The copper gate needs a hinge.']
    assert not con.execute("select 1 from summary_candidates where summary_text like '%Roof%' or summary_text like '%Glass%'").fetchall()
    store.close(); native.close()
    print('paired summary normalization, casefold skip, title fallback and source excerpts passed')
