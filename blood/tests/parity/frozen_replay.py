"""Multi-target fixed replay on disposable data against two isolated Python imports."""
import hashlib
import json
import os
import runpy
import subprocess
import sys
from lifecycle import fixture
from reader import ROOT, Path

oracle = """
import json, sys
from pathlib import Path
from cortex.scripts import frozen_evalset as f
with f.private_database_snapshot(Path(sys.argv[1])) as snap:
    store = f.CortexStore(snap)
    try:
        labels, retired = f.retire_unretrievable(store, f.load_labels(Path(sys.argv[2])))
        summary = f.evaluate(store, labels, top_k=6, token_budget=700, policy='fixed', min_cases=8)['summary']
        del summary['retrieval_latency_ms']
        print(json.dumps([summary, retired]))
    finally:
        store.close()
"""
binary = ROOT / 'cortex-bin'
with fixture() as (store, db, c):
    db = db.resolve()

    env = dict(PATH='', HOME=str(db.parent), HERMES_HOME=str(db.parent), CORTEX_HOME=str(db.parent),
               CORTEX_LIVE_DISCOVERY='0', CORTEX_SEMANTIC_WEIGHT='0', CORTEX_PRELOAD='0')
    docs = json.loads((ROOT / 'fixture.json').read_text())['documents']
    ids = [store.add_memory(text, source_type='benchmark', source_category='TOOL_VERIFIED',
                            approval_state='operator_approved', storage_policy='explicit')[0] for text in docs]
    frozen_bytes = (ROOT / 'tests/parity/fixtures/frozen.json').read_bytes()
    assert hashlib.sha256(frozen_bytes).hexdigest() == '7a43be7987b98aabce69f6f49541b3f5359fef2a80d0c2a33def8a1338c3b8ac'
    frozen = json.loads(frozen_bytes)
    cases = [dict(case_id=f'fictional-label-{i}', query=q, relevant_memory_ids=[ids[int(uid[4:])]])
             for i, (q, uid) in enumerate(frozen) if uid]
    cases[0]['relevant_memory_ids'].extend([ids[0], ids[1]])
    cases.extend([
        dict(case_id='fictional-empty', query='unrelatedzzz', relevant_memory_ids=[ids[2]]),
        dict(case_id='fictional-gone', query='missing label', relevant_memory_ids=[ids[1], 'gone']),
        dict(case_id='fictional-archived', query='archived label', relevant_memory_ids=[ids[-1]]),
    ])
    with c:
        c.execute("UPDATE memories SET state='archived' WHERE id=?", (ids[-1],))
    mark = c.execute('pragma data_version').fetchone()[0]
    data = ('# synthetic only\r\n\n' + ''.join(json.dumps(x)+'\n' for x in cases)).encode()
    labels = db.parent/'cases.jsonl'
    labels.write_bytes(data)
    config = dict(labels_sha256=hashlib.sha256(data).hexdigest(), case_count=len(cases), min_cases=8)

    def run(code, cfg=config, raw=data, report=False):
        p = subprocess.run([binary, '--evaluate', db, json.dumps(cfg)], input=raw,
                           capture_output=True, timeout=20, env=env)
        assert p.returncode == code and not p.stderr, (p.returncode, code)
        if code == 2 and not report:
            assert not p.stdout
            return
        assert all(x.encode() not in p.stdout for x in [*ids, 'fictional-', str(db), 'Mara'])
        return json.loads(p.stdout)

    observed = run(2, report=True)
    assert observed['gate'] == 'missing_baseline'
    summary = observed['summary'].copy()
    latency = summary.pop('retrieval_latency_ms')
    assert 0 < latency['p50_ms'] <= latency['p95_ms'] <= latency['p99_ms'] <= latency['maximum_ms']
    for index, root in enumerate((Path(os.environ['CORTEX_SRC']), ROOT.parent)):
        alias = db.parent/str(index)
        alias.mkdir()
        (alias/'cortex').symlink_to(root, target_is_directory=True)
        expected = json.loads(subprocess.check_output([sys.executable, '-B', '-c', oracle, db, labels],
                              env=dict(env, PYTHONPATH=str(alias)), cwd=alias, timeout=30))
        assert [summary, observed['cases_retired']] == expected, (summary, expected)
    assert observed['cases_retired'] == 2
    pinned = dict(hit_at_k=0.84, mean_recall_at_k=0.82, mrr=0.84, zero_result_rate=0.08)
    base = dict(labels_sha256=config['labels_sha256'], policy='fixed', top_k=6, token_budget=700, metrics=pinned)
    assert run(0, dict(config, baseline=base))['gate'] == 'pass'
    for key in ('hit_at_k', 'mean_recall_at_k', 'mrr', 'zero_result_rate'):
        changed = dict(summary, **{key: 0 if key == 'zero_result_rate' else 1})
        assert run(1, dict(config, baseline=dict(base, metrics=changed)))['gate'] == 'regression'
    for cfg in (dict(config, min_cases=len(cases)), dict(config, case_count=len(cases)+1),
                dict(config, baseline=dict(base, metrics={})), dict(config, baseline=dict(base, labels_sha256='')),
                dict(config, policy='adaptive', baseline=base), dict(config, top_k=0),
                {k:v for k,v in config.items() if k!='min_cases'}):
        run(2, cfg)
    run(2, raw=data+b' ')
    for bad in (b'{}', b'{', json.dumps(cases[0]).encode(), b'{"case_id":"new","query":"abc","relevant_memory_ids":[]}'):
        raw = data+bad
        run(2, dict(config, labels_sha256=hashlib.sha256(raw).hexdigest(), case_count=len(cases)+1), raw)
    # "across" requests two graph hops. Never label a depth-one replay adaptive.
    run(2, dict(config, policy='adaptive'))
    matched = b''.join(json.dumps(x).encode()+b'\n' for x in cases if 'across' not in x['query'])
    subset = dict(config, case_count=len(cases)-1, labels_sha256=hashlib.sha256(matched).hexdigest())
    ablations = {}
    for policy in ('fixed', 'no_graph', 'no_expansion', 'adaptive'):
        trial = run(2, dict(subset, policy=policy), matched, report=True)
        assert trial['summary']['cases'] == summary['cases']-1
        ablations[policy] = trial['summary']
    assert c.execute('pragma data_version').fetchone()[0] == mark
    # Exercise the actual upstream builder on synthetic used events only.
    for item in cases[:8]:
        for target in item['relevant_memory_ids']:
            store.log_access(target, 'used', query=item['query'])
    builder = runpy.run_path(str(Path(os.environ['CORTEX_SRC'])/'scripts/build_frozen_evalset.py'))
    selected, counts = builder['build_cases'](c, limit=240, max_relevant=4)
    assert counts['frozen_cases']==8 and counts['used_rows_considered']==10
    encoded = ''.join(json.dumps(row, sort_keys=True)+'\n' for row in selected).encode()
    labels.write_bytes(encoded)
    manifest = builder['manifest_for'](set_id='synthetic', labels_path=labels, cases=selected,
                                       counts=counts, connection=c, selection={})
    metadata = {key:manifest[key] for key in ('case_count','labels_sha256')}
    built = run(2, dict(metadata, min_cases=8), encoded, report=True)
    assert built['summary']['cases']==8 and built['cases_retired']==0
    def used(*args, code=0):
        p = subprocess.run([binary, args[0], db, *args[1:]], capture_output=True, env=env, timeout=15)
        assert p.returncode == code and not p.stderr, (args[0], p.returncode)
        assert not any(x.encode() in p.stdout for x in [*ids, 'Mara', str(db)])
        return json.loads(p.stdout) if p.stdout else None

    assert used('--freeze-used', code=2) is None
    native = used('--freeze-used', '8')
    canonical = sorted(selected, key=lambda row: builder['normalize_query'](row['query']))
    expected_lines = ''.join(json.dumps(dict(schema_version=1, case_id=f'used-{i}', query=x['query'],
                                relevant_memory_ids=x['relevant_memory_ids']), separators=(',', ':'))+'\n'
                             for i,x in enumerate(canonical,1))
    assert native == dict(case_count=8, min_cases=8, labels_sha256=hashlib.sha256(expected_lines.encode()).hexdigest())
    replay = used('--evaluate-used', json.dumps(native), code=2)
    assert replay['gate']=='missing_baseline'
    for key in pinned:
        assert replay['summary'][key] == built['summary'][key]
    used_baseline = dict(base, labels_sha256=native['labels_sha256'], metrics=built['summary'])
    assert used('--evaluate-used', json.dumps(dict(native, baseline=used_baseline)))['gate']=='pass'
    store.log_access(ids[1], 'used', query='tool_result sample to ignore')
    assert used('--freeze-used', '8')==native
    store.log_access(ids[2], 'used', query=cases[0]['query'].upper())
    assert used('--evaluate-used', json.dumps(native), code=2) is None
    assert used('--freeze-used', '8')['labels_sha256']!=native['labels_sha256']
    print(json.dumps(dict(fixed=summary, retired=2, references=2, ablations=ablations, used_cases=8), sort_keys=True))
