"""Pinned synthetic single-target evaluation, database and output privacy gates."""
from reader import ROOT, _cortex_modules, json, subprocess
from lifecycle import fixture
from hashlib import sha256

PIN = "7a43be7987b98aabce69f6f49541b3f5359fef2a80d0c2a33def8a1338c3b8ac"
labels = (ROOT/'tests/parity/fixtures/frozen.json').read_bytes()
assert sha256(labels).hexdigest() == PIN
with fixture() as (s, db, c):
    db = db.resolve()  # SQLite NOFOLLOW rejects Darwin system /var aliases.

    env = {'PATH':'','HOME':str(db.parent)}
    for i, doc in enumerate(json.loads((ROOT/'fixture.json').read_text())['documents']):
        subprocess.run([ROOT/'cortex-bin','--write-db',db,'remember',f'doc-{i}',doc],
                       env=env, capture_output=True, check=True)
    retriever = _cortex_modules()[1](s,semantic_weight=0.0,semantic_pool=1,
                                     semantic_model_id=None,semantic_floor=0.0)
    retriever.density_budget_enabled = False
    expected = dict(cases=0, targets=0, hits=0, first=0, correct_abstentions=0)
    for query, target in json.loads(labels):
        ids = [h.memory['id'] for h in retriever.search(query,limit=6,token_budget=700,graph_depth=0)]
        expected['cases'] += 1
        expected['targets'] += bool(target)
        expected['hits'] += target in ids
        expected['first'] += target in ids[:1]
        expected['correct_abstentions'] += not target and not ids
    before = c.execute('pragma data_version').fetchone()[0]
    def run(data):
        return subprocess.run([ROOT/'cortex-bin','--frozen',db,PIN],input=data,
                              capture_output=True,timeout=15,env=env)
    a,b = run(labels),run(labels)
    assert a.returncode == b.returncode == 0 and not a.stderr and not b.stderr
    assert json.loads(a.stdout) == expected, (a.stdout, expected)
    assert a.stdout == b.stdout and all(type(x) is int for x in json.loads(a.stdout).values())
    changed = labels.replace(b'doc-0',b'doc-1',1)
    assert sha256(changed).hexdigest() != PIN
    bad = run(changed)
    assert bad.returncode == 2 and not bad.stdout and not bad.stderr
    # Re-pin only in this isolated negative control to distinguish a report
    # change from merely rejecting a different input hash.
    alternate = subprocess.run([ROOT/'cortex-bin','--frozen',db,sha256(changed).hexdigest()],
                               input=changed, capture_output=True, check=True, timeout=15, env=env)
    assert json.loads(alternate.stdout)['hits'] == expected['hits'] - 1
    assert sha256(alternate.stdout).digest() != sha256(a.stdout).digest()
    assert before == c.execute('pragma data_version').fetchone()[0]
    print(expected,sha256(a.stdout).hexdigest())
