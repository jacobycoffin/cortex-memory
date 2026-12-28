"""Actual provider CLI + stdio, equal synthetic history and a fixed rank control."""
import json
import subprocess
from lifecycle import fixture
from reader import ROOT, read

binary = ROOT/'cortex-bin'
with fixture() as (store, db, c):
    db = db.resolve()
    env = dict(PATH='', HOME=str(db.parent))

    def invoke(*args, data=None, write=False, reject=False):
        launch = dict(env, CORTEX_BLOOD_WRITES='yes', CORTEX_BLOOD_SESSION='synthetic') if write else env
        p = subprocess.run([binary, *args], env=launch, input=data, text=True,
                           timeout=10, capture_output=True)
        assert p.returncode == (2 if reject else 0) and not p.stderr, (args[0], p.returncode)
        if reject:
            assert not p.stdout
        return p.stdout

    def search(client, query):
        if client == 'cli':
            return json.loads(invoke('--provider', 'cortex', db, query))['evidence']
        commands = [dict(method='initialize', params={}),
                    dict(method='tools/call', params=dict(name='memory_search', arguments=dict(query=query)))]
        data = ''.join(json.dumps(dict(jsonrpc='2.0', id=i+1, **cmd))+'\n' for i,cmd in enumerate(commands))
        messages = invoke('--mcp', '--provider', 'cortex', db, data=data).splitlines()
        assert len(messages) == 2
        return json.loads(messages[-1])['result']['structuredContent']['evidence']

    first = 'The cedar workshop uses a violet lantern.'
    second = 'The cedar workshop uses an amber lantern.'
    query = 'cedar workshop lantern'
    for _ in range(2):
        assert invoke('--provider-event', 'cortex', db, 'add', 'memory', first, write=True) == 'PENDING\n'
    proposal, = c.execute('SELECT proposal_id, recurrence_count FROM memory_creation_proposals').fetchall()
    assert proposal[1] == 2
    for client in ('cli', 'mcp'):
        assert not search(client, query)
    store.review_memory_creation(proposal[0], 'remember')
    uid, = c.execute('SELECT id FROM memories').fetchone()
    pairs = []
    for session in (1, 2, 3):
        if session == 2:
            # The oracle supplies the correction, never a privileged native overwrite.
            assert store.correct_memory(uid, second)
            assert len(store.versions(uid)) == 2
        for turn, q in enumerate((query, 'translate cedar workshop lantern', 'hello'), 1):
            needed = turn == 1
            control = read(db, 'rank-seeds', q, 6, 700)
            fixed = [store.get_memory(x['id'])['content'] for x in control]
            for client in ('cli', 'mcp'):
                actual = [x['content'] for x in search(client, q)]
                target = first if session == 1 else second
                assert actual == ([target] if needed else [])
                def arm(items):
                    return [len(items), int(needed and target in items), int(session>1 and first in items),
                            proposal[1]-1 if session==turn==1 else 0, None, int(session==turn==1)]
                pairs.append([client, session, turn, needed, session>1 and needed, arm(fixed), arm(actual)])

    def report(rows):
        return json.loads(invoke('--usefulness', data=json.dumps(rows)))
    result = report(pairs)
    assert result['paired_turns'] == 18 and len(result['cohorts']) == 8
    for row in result['cohorts']:
        all_sessions = row['period']=='all'
        assert row['correction_uptake']==1 and row['correction_probes']==2
        assert row['repeated_instructions']==row['manual_reviews']==int(all_sessions)
        assert row['success_rate'] is None and row['outcome_observations']==0
        if row['policy']=='candidate':
            assert row['coverage']==row['abstention_on_unneeded']==1 and row['irrelevant_turns']==0
        else:
            assert row['irrelevant_turns']==(3 if all_sessions else 2)
    # Numeric contract controls, distinct from observed retrieval. No provider answers.
    sample = [['mac', 2, 1, True, True, [1,0,1,None,'failure',None], [0,0,0,2,'neutral',1]],
              ['mac', 2, 2, True, False, [1,1,0,None,'success',None], [1,1,0,0,None,0]]]
    candidate, fixed = [x for x in report(sample)['cohorts'] if x['period']=='all']
    assert fixed['success_rate']==0.5 and fixed['manual_reviews'] is None
    assert candidate['success_rate'] is None and candidate['coverage']==0.5
    assert fixed['correction_uptake']==candidate['correction_uptake']==0
    for invalid in ([], sample*2, [sample[0][:-1]], [['invalid', *sample[0][1:]]],
                    [[*sample[0][:6], [0,1,0,0,None,1]]]):
        invoke('--usefulness', data=json.dumps(invalid), reject=True)
    print(json.dumps([x for x in result['cohorts'] if x['period']=='all'], sort_keys=True))
