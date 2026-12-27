"""Pinned deterministic write path; no profiles, models or remote judge."""
import dataclasses, json, sqlite3
from reader import isolate, read, tempfile, Path
from refusal import invoke, samples

with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    from _cortex_bench_src import extraction, refinery
    turns = ['My timezone is Eastern and I prefer green apples and the server runs on Tuesdays.',
             'Remember that today the harbor gate closes at sunset.',
             'The project uses the schedule from last Wednesday.',
             'The fix was verified with a clean restart yesterday.',
             'The server was configured on February 29.',
             'The project requires the chart in 4 days.',
             'The project uses the chart from yesterday (2020-06-07).',
             'I prefer green apples; I prefer green apples; The project requires sunlight.',
             'I want you to run this today. My role is navigator.',
             'Remember that the harbor gate closes at sunset.', 'The decision is to use canvas.',
             'The server uses ports 8100, 8101 and 8102.', 'The fix was verified with a clean restart.',
             'I successfully completed the configured task.', 'The project uses `sand and clay` and the server runs locally.',
             'Remind me about the lighthouse. What version is installed?',
             ';'.join(f'The project uses color number {i}' for i in range(12))]
    for role in ('user','assistant'):
        for text in turns:
            expected = [dataclasses.asdict(x) for x in extraction.extract_candidates(text,role=role)]
            assert json.loads(invoke('--preview',role,text)) == expected, (role,text,expected)
    keys_store=Store(Path(home)/'keys.db')
    for fact in extraction.extract_candidates(turns[0]):
        keys_store.propose_memory_creation(fact.content,kind=fact.kind)
    keys=[r[0] for r in keys_store._conn.execute('select proposal_key from memory_creation_proposals order by rowid')]
    assert len(set(keys))==3
    for _ in range(2):
        assert json.loads(invoke('--preview-keys','user',turns[0]))==keys
    keys_store.close()
    cases = [('vault_markdown','Vault note: Harbor Path: docs Section: Pier The tide rolls in.'),
             ('document','The harbor gates close at seven.'), ('conversation','```print(42)```'),
             ('conversation','[INFO] start [WARN] slow [ERROR] stop'),('conversation','git status git log'),
             ('conversation','TBD'), ('conversation','Build completed successfully.'),
             ('conversation','Tool execution observation: no changes'), ('conversation','The atlas contains star charts.'),
             ('conversation','{"section":"lighthouse","number":12}'), ('conversation','width: 100 height: 200 size: large')]
    for source,text in cases:
        want = refinery.classify_record_role(dict(content=text,source_type=source))
        actual = json.loads(invoke('--preview',source,text))
        assert actual == want,(text,actual,want)
        if (source,text) in (cases[0], cases[2], cases[3]):
            assert actual['record_role'] == 'reference' and actual['reasons']
        assert json.loads(invoke('--preview',source,text)) == actual
    print('matched extraction and role objects',len(turns)*2,len(cases))
    db=Path(home)/'blood.db'
    invoke('--init-db',db)
    store=Store(Path(home)/'control.db')
    n=sqlite3.connect(db)
    def event(op,uid,value,code=0):
        return invoke('--write-db',db,op,uid,value,code=code)
    for source,text in cases[2:8]:
        assert not event('stage','unsafe',text,1)
    assert event('stage','unsafe',turns[0]+samples[0],1)=='REFUSED\n'
    assert not n.execute('select * from memory_creation_proposals').fetchall()
    for action,word in [('remember','lighthouse'),('reject','breakwater')]:
        text=('The northern lighthouse uses an amber beacon for navigation.' if action=='remember'
              else 'The breakwater protects an orchard from waves during storms.')
        for _ in range(2):
            store.propose_memory_creation(text)
            event('stage',word,text)
        c=store._conn
        def compare():
            for sql in ['select proposal_key,candidate_hash,content,status,recurrence_count,decision_action from memory_creation_proposals order by content',
                        'select content,state,approval_state from memories order by content',
                        'select action,reversed_at is not null from operator_review_decisions order by rowid']:
                a,b=[list(map(tuple,conn.execute(sql))) for conn in (c,n)]
                assert a==b,(sql,a,b)
            assert not list(n.execute('pragma foreign_key_check'))
        compare()
        assert not read(db,'rank',word)
        pid=c.execute('select proposal_id from memory_creation_proposals where content=?',(text,)).fetchone()[0]
        store.review_memory_creation(pid,action)
        n.execute("create trigger stop before insert on operator_review_decisions begin select raise(abort,'fail');end")
        event('review',word,action,1)
        assert not read(db,'rank',word)
        n.execute('drop trigger stop')
        event('review',word,action)
        compare()
        event('review',word,action,1)
        assert bool(read(db,'rank',word)) == (action=='remember')
        if action=='remember': event('stage','duplicate',text,1)
        rid=c.execute('select review_id from memory_creation_proposals where proposal_id=?',(pid,)).fetchone()[0]
        assert store.undo_review_decision(rid)
        event('review',word,'undo')
        compare()
        assert not read(db,'rank',word)
    n.close()
    store.close()
    print('matched proposal keys, recurrence, status, approval, reversal; rollback and visibility passed')
