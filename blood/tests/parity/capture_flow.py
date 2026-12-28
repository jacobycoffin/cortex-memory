"""Disposable episode-to-review flow. No provider inputs or profile discovery."""
import os, sys
from reader import ROOT, Path, isolate, read, json, tempfile, _cortex_modules
from refusal import invoke, samples

with tempfile.TemporaryDirectory() as home:
    if sys.argv[1:] == ['--main']:
        os.environ.update(HOME=home, HERMES_HOME=home, CORTEX_HOME=home,
                          CORTEX_DB=home+'/test.db', CORTEX_SEMANTIC_WEIGHT='0',
                          CORTEX_PRELOAD='0', CORTEX_MODEL_DIR=home+'/missing',
                          CORTEX_PYDEPS=home+'/missing', CORTEX_LIVE_DISCOVERY='0',
                          CORTEX_SRC=str(ROOT.parent))
        Store = _cortex_modules()[0]
    else:
        assert not sys.argv[1:]
        Store = isolate(home)
    db = Path(home)/'private.db'
    store = Store(db)
    oracle = Store(Path(home)/'oracle.db')
    db.chmod(0o600)
    c = store._conn
    from _cortex_bench_src import promotion_gate, extraction

    def write(op, uid, value, fail=False):
        result = invoke('--write-db', db, op, str(uid), value, code=int(fail))
        assert result == ('' if fail else 'OK\n')

    def episode(text, sid='marina', day=1, assistant=''):
        with c:
            return c.execute("""insert into episodes(session_id,user_content,assistant_content,created_at,content_hash)
                values(?,?,?,?,lower(hex(randomblob(16))))""", (sid,text,assistant,f'2025-03-{day:02}')).lastrowid

    def capture(e, role='user', axis='channel', audience='Harbor', fail=False):
        write('capture',e,json.dumps([role,axis,audience]),fail)

    def rows(sql):
        return list(map(tuple,c.execute(sql)))

    def count(table):
        return rows('select count(*) from '+table)[0][0]

    table = 'memory_creation_proposals'
    statement = 'I prefer concise summaries of the lighthouse schedule.'
    for text in ['Hello!', 'I want you to use the project calendar.', 'I prefer longer answers this time.',
                 'Just for this reply I prefer purple markers.']:
        capture(episode(text))
    assert not count(table)
    capture(episode(statement+' '+samples[0]),fail=True)
    capture(episode(statement),axis='unknown',fail=True)
    capture(episode(statement),audience='*',fail=True)
    assert not count(table)
    assert read(db,'capture-queue')==[]
    a = episode(statement)
    capture(a)
    capture(a)
    capture(a,audience='Elsewhere',fail=True)
    pid,key,kind,label,n = rows("select proposal_id,proposal_key,kind,candidate_json->>'signal',recurrence_count from "+table)[0]
    assert (kind,label,n)==('preference','preference',1)
    fact, = extraction.extract_candidates(statement)
    oracle.propose_memory_creation(fact.content, kind=fact.kind,source_category='USER_STATED',scope={'channel':'Harbor'})
    assert key==oracle._conn.execute('select proposal_key from '+table).fetchone()[0]
    assert not count('memories')
    for i in (2,3):
        capture(episode(statement,day=i))
    assert not promotion_gate.ready(store,statement).ready
    write('review',pid,'promote',True)
    b = episode(statement,'island',4)
    capture(b)
    assert promotion_gate.ready(store,statement).ready
    assert read(db,'capture-queue')==[dict(id=pid,content=statement,kind='preference',signal='preference',
        source='USER_STATED',scope={'channel':'Harbor'},episodes=4,sessions=2,days=4)]
    assert rows('select recurrence_count from '+table)==[(4,)]
    with c:
        c.execute("update episodes set user_content='changed' where id=?",(a,))
    write('review',pid,'promote',True)
    with c:
        c.execute("update episodes set user_content=? where id=?",(statement,a))
        c.execute("create trigger stop before insert on operator_review_decisions begin select raise(abort,'stop'); end")
    write('review',pid,'promote',True)
    assert not count('memories') and not count('memory_fts')
    c.execute('drop trigger stop')
    write('review',pid,'promote')
    mid,scope,origin,approval,kind = rows('select id,scope_json,origin_source_category,approval_state,kind from memories')[0]
    assert (json.loads(scope),origin,approval,kind)==({'channel':'Harbor'},'USER_STATED','operator_approved','preference')
    assert len(promotion_gate.citations(store,mid))==4
    assert rows("select term_key,term_value from memory_context_terms where term_type='scope'")==[('channel','harbor')]
    with c:
        c.execute('update memories set pinned=1')
    write('review',pid,'undo',True)
    with c:
        c.execute('update memories set pinned=0')
    write('review',pid,'undo')
    assert rows('select state from memories')==[('archived',)]
    assert not read(db,'rank','lighthouse')
    capture(episode('Hello',assistant='The fix was verified with a clean restart.'),'assistant','','')
    other,signal = rows("select proposal_id,candidate_json->>'signal' from "+table+" where source_category='AGENT_INFERENCE'")[0]
    assert signal=='hypothesis'
    write('review',other,'promote',True)
    with c:
        c.execute("update memory_creation_proposals set candidate_json=json_set(candidate_json,'$.scope',json_object('project','Other')) where proposal_id=?",(other,))
    write('review',other,'remember',True)
    with c:
        c.execute("update memory_creation_proposals set candidate_json=json_set(candidate_json,'$.scope',json('{}')) where proposal_id=?",(other,))
    write('review',other,'reject')
    write('review',other,'undo')
    write('review',other,'remember')
    assert rows("select kind,origin_source_category from memories where state='active'")==[('procedure','AGENT_INFERENCE')]
    assert rows("select confidence from memories where state='active'")==[(0.55,)]
    capture(episode('The project requires the chart in 4 days.'),axis='project',audience='Compass')
    assert '2025-03-05' in rows("select content from memory_creation_proposals where kind='semantic'")[0][0]
    assert not rows('pragma foreign_key_check')
    store.close()
    oracle.close()
    print('PASS episode grouping, source and scope integrity, promotion, rollback and undo')
