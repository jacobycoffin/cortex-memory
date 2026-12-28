"""Differential checks for the content-free history projection."""
import json
from lifecycle import fixture, module
from reader import add, read


with fixture() as (store, db, c):
    first = add(store, 'The lighthouse uses an amber beacon.')
    second = add(store, 'The workshop has a blue awning.')
    third = add(store, 'The watchtower has a copper roof.')
    oracle = module('archaeology')

    def history(uid=''):
        actual, = read(db, 'observe-history', uid)
        assert actual['version'] == 1 and actual['days'] == 90
        for private in (first, second, third, 'amber', 'sensitive', 'private'):
            assert private not in json.dumps(actual)
        return actual

    def compare(uid):
        expected = oracle.effects(store, uid).as_dict()
        observed, = history(uid)['effects']
        for key, value in observed.items():
            if key != 'score':
                assert expected[key] == value, (key, expected[key], value)

    compare(first)
    assert not history('missing')['effects']
    assert not history()['effects']
    with c:
        for uid, events in [(first, ['selected','injected','used']*2),
                            (second, ['injected']*6), (third, ['used']*3)]:
            c.executemany("""insert into access_log(memory_id,event,query,session_id,created_at)
                values(?,?,'sensitive',?,strftime('%Y-%m-%dT%H:%M:%f+00:00','now','-1 day'))""",
                [(uid,event,'private'+str(i)) for i,event in enumerate(events)])
        c.execute("insert into access_log(memory_id,event,created_at) values(?,'used','2000-01-01')",(first,))
        c.executescript("""
            CREATE TABLE memory_tool_links(memory_id TEXT, execution_id TEXT, created_at TEXT);
            CREATE TABLE memory_outcomes(memory_id TEXT, outcome TEXT, created_at TEXT);
            CREATE TABLE self_corrections(superseded_id TEXT, correction_id TEXT, created_at TEXT);
        """)
        for table, values in [('memory_tool_links',['private','sensitive']),
                              ('memory_outcomes',['success','failure','failure']),
                              ('self_corrections',['private'])]:
            c.executemany(f"insert into {table} values(?,?,datetime('now','-1 day'))",
                          [(first,value) for value in values])
    store.add_edge(first,third,'related',evidence_type='fixture')
    for uid in (first,second,third):
        compare(uid)
    expected = oracle.most_influential(store)
    actual = history()
    assert [v['score'] for v in actual['effects']] == [v['score'] for v in expected]
    assert actual['silently_useless'] == [{'injected':6,'used':0}]
    assert [v['injected'] for v in oracle.silently_useless(store)] == [6]
    print('PASS private history, optional ledgers, recent effects, scores and repeated unused injections')
