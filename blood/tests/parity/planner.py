"""P-COG-01: compare full default plans without any DB or Python on native PATH."""
import importlib
import json
import math
import subprocess
import tempfile
from schema import ROOT, isolate
from reader import add, Path

queries = [
    '', 'HELLO!', 'good   morning', 'okay', 'Sounds good.', 'Thank you!',
    'calculate 76', 'rewrite the following text', 'translate my notes',
    'solve (-2.5) ** 2 + 1?', "what's 42/6?", '4 - 2', '12 * 7',
    'focus closely on a command', 'pay close attention to the schema',
    'use detailed memory about colors', 'compare the lanterns',
    'Which server did we use last year?', '2012', 'in 1988 or 2002?',
    'x1988', '2200', 'during the summer', 'current address',
    'my github profile', 'github repository', 'run a test', 'the design',
    'plan an outing', 'trade-offs', 'how much flour?', 'who is there?',
    'thanks again', 'lol great', 'how are you?', 'orange blossom',
    'how do we build this?', 'what is the strategy?', 'still available?',
    'word2025x', '1999-2001', 'a\tplan\nfor tomorrow', 'choose herbs',
    'the toolshed', 'just checking on the garden in spring', 'the root cause',
]
queries += [q['query'] for q in json.loads((ROOT/'fixture.json').read_text())['queries']]
with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    plan = importlib.import_module('_cortex_bench_src.cognition').plan_recall
    modes = set()
    for q in queries:
        target = plan(q).as_dict()
        actual = json.loads(subprocess.check_output([ROOT/'cortex-bin','--plan',q],cwd=tmp,
                            env={'HOME':tmp,'PATH':'','CORTEX_DB':tmp+'/absent'},timeout=5))
        assert math.isclose(actual.pop('threshold'),target.pop('threshold'),abs_tol=1e-12),q
        assert actual==target,(q,actual,target)
        modes.add(actual['mode'])
    assert modes == {'none','lean','procedural','focused','deep','planning','lookup'}
    print('default plan fields matched:',len(queries),sorted(modes))
    db = Path(tmp)/'planning.db'
    def planned(q):
        return subprocess.run([ROOT/'cortex-bin','--planned-rank',db,q],capture_output=True,
                              env={'HOME':tmp,'PATH':''},timeout=5)
    for q in queries:
        if not plan(q).needs_memory:
            response = json.loads(planned(q).stdout)
            assert response['rows'] == [] and response['plan']['reason'] == plan(q).reason != ''
    assert not db.exists() and planned('what is the lantern?').returncode == 1
    store = Store(db)
    db.chmod(0o600)
    try:
        uid = add(store,'The lantern is on the shelf.')
        assert not json.loads(planned('lantern in 2015').stdout)['rows']
        assert planned('lantern last year').returncode == 1
        for q in ['lantern', 'my lantern', 'compare lantern', 'lantern command',
                  'lantern strategy', 'what is the lantern?']:
            response = json.loads(planned(q).stdout)
            assert response['rows'][0]['id'] == uid,q
            assert len(response['rows']) <= plan(q).limit
            assert sum(row['cost'] for row in response['rows']) <= plan(q).token_budget
    finally:
        store.close()
    print('none bypassed missing DB; six active plans returned fixture within ceilings')
