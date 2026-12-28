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
        policy = sys.argv[3] if len(sys.argv) > 3 else 'fixed'
        min_cases = int(sys.argv[4]) if len(sys.argv) > 4 else 8
        allow_small = bool(int(sys.argv[5])) if len(sys.argv) > 5 else False
        summary = f.evaluate(store, labels, top_k=6, token_budget=700, policy=policy,
                             min_cases=min_cases, allow_small_sample=allow_small)['summary']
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
    assert 'retrieval_stages' not in observed
    diagnostic = run(2, dict(config, diagnose_misses=True), report=True)
    stages = diagnostic['retrieval_stages']
    assert set(stages) == {'skipped', 'outside_pool', 'filtered', 'not_selected', 'hit'}
    assert sum(stages.values()) == observed['summary']['cases']
    assert stages['hit'] == round(observed['summary']['hit_at_k'] * sum(stages.values()))
    assert diagnostic['gate'] == observed['gate']
    for key, value in observed['summary'].items():
        if key != 'retrieval_latency_ms':
            assert diagnostic['summary'][key] == value
    for bad in (1, 'true', None):
        run(2, dict(config, diagnose_misses=bad))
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

    def oracle_run(raw, policy='fixed', min_cases=8, allow_small=False):
        oracle_labels = db.parent/'oracle-labels.jsonl'
        oracle_labels.write_bytes(raw)
        args = [sys.executable, '-B', '-c', oracle, db, oracle_labels, policy,
                str(min_cases), '1' if allow_small else '0']
        return json.loads(subprocess.check_output(
            args, env=dict(env, PYTHONPATH=str(alias)), cwd=alias, timeout=30))
    assert observed['cases_retired'] == 2
    pinned = dict(hit_at_k=0.84, mean_recall_at_k=0.82, mrr=0.84, zero_result_rate=0.08)
    base = dict(labels_sha256=config['labels_sha256'], policy='fixed', top_k=6, token_budget=700, metrics=pinned)
    assert run(0, dict(config, baseline=base))['gate'] == 'pass'
    representative = run(2, dict(config, allow_small_sample=True), report=True)['sample_size']
    assert representative['cases'] == observed['summary']['cases']
    assert representative['representative'] is True and representative['small_sample_override'] is False
    for key in ('hit_at_k', 'mean_recall_at_k', 'mrr', 'zero_result_rate'):
        changed = dict(summary, **{key: 0 if key == 'zero_result_rate' else 1})
        assert run(1, dict(config, baseline=dict(base, metrics=changed)))['gate'] == 'regression'
    # Small-sample reports require an explicit boolean opt-in, keep the default
    # minimum, carry an exploratory stamp, and cannot pass a baseline gate.
    small_raw = ''.join(json.dumps(x)+'\n' for x in cases[1:3]).encode()
    small_hash = hashlib.sha256(small_raw).hexdigest()
    small_cfg = dict(labels_sha256=small_hash, case_count=2, min_cases=8)
    run(2, small_cfg, small_raw)
    run(2, dict(labels_sha256=small_hash, case_count=2), small_raw)
    small = run(2, dict(small_cfg, allow_small_sample=True), small_raw, report=True)
    assert small['gate'] == 'missing_baseline'
    size = small['sample_size']
    assert size['cases'] == 2 and size['minimum_recommended'] == 8
    assert size['small_sample_override'] is True and size['representative'] is False
    assert 'note' in size
    default_min = run(2, dict(labels_sha256=small_hash, case_count=2, allow_small_sample=True),
                      small_raw, report=True)
    assert default_min['sample_size']['minimum_recommended'] == 200
    assert default_min['sample_size']['small_sample_override'] is True
    small_baseline = dict(labels_sha256=small_hash, policy='fixed', top_k=6, token_budget=700,
                          metrics={key: small['summary'][key] for key in pinned})
    assert run(2, dict(small_cfg, allow_small_sample=True, baseline=small_baseline),
               small_raw,report=True)['gate'] == 'small_sample'
    for cfg in (dict(config, min_cases=len(cases)), dict(config, case_count=len(cases)+1),
                dict(config, baseline=dict(base, metrics={})), dict(config, baseline=dict(base, labels_sha256='')),
                dict(config, policy='adaptive', baseline=base), dict(config, top_k=0),
                dict(config, allow_small_sample=1), dict(config, allow_small_sample='true'),
                {k:v for k,v in config.items() if k!='min_cases'}):
        run(2, cfg)
    run(2, raw=data+b' ')
    for bad in (b'{}', b'{', json.dumps(cases[0]).encode(), b'{"case_id":"new","query":"abc","relevant_memory_ids":[]}'):
        raw = data+bad
        run(2, dict(config, labels_sha256=hashlib.sha256(raw).hexdigest(), case_count=len(cases)+1), raw)
    # Undated historical adaptive plans match the oracle instead of being
    # refused, without fabricating a year for as_of.
    guard_raw = (json.dumps(dict(case_id='fictional-history',
        query='Which backend did we previously use for the across migration?',
        relevant_memory_ids=[ids[0]]))+'\n').encode()
    guard_cfg = dict(labels_sha256=hashlib.sha256(guard_raw).hexdigest(), case_count=1,
                     min_cases=1, allow_small_sample=True, policy='adaptive')
    guard = run(2, guard_cfg, guard_raw, report=True)
    assert guard['gate'] == 'missing_baseline'
    guard_summary = guard['summary'].copy()
    del guard_summary['retrieval_latency_ms']
    assert [guard_summary, guard['cases_retired']] == oracle_run(guard_raw, 'adaptive', 1, True)
    history_cases = [
        dict(case_id='fictional-history-focused',
             query='Where did Mara previously leave her red umbrella?',
             relevant_memory_ids=[ids[0]]),
        dict(case_id='fictional-history-deep',
             query='Which umbrella did Mara previously use across the library visit?',
             relevant_memory_ids=[ids[0]]),
    ]
    history_raw = ''.join(json.dumps(x)+'\n' for x in history_cases).encode()
    history_cfg = dict(labels_sha256=hashlib.sha256(history_raw).hexdigest(),
                       case_count=len(history_cases), min_cases=1, allow_small_sample=True,
                       policy='adaptive')
    history = run(2, history_cfg, history_raw, report=True)
    assert history['gate'] == 'missing_baseline'
    history_summary = history['summary'].copy()
    del history_summary['retrieval_latency_ms']
    assert history_summary['hit_at_k'] == 1, history
    assert [history_summary, history['cases_retired']] == oracle_run(history_raw, 'adaptive', 1, True)
    # Credential-bearing labels still fail closed for undated historical plans.
    secret_raw = (json.dumps(dict(case_id='fictional-secret',
        query='Please use password: hunter2 to open the across cabinet previously',
        relevant_memory_ids=[ids[0]]))+'\n').encode()
    secret_cfg = dict(labels_sha256=hashlib.sha256(secret_raw).hexdigest(), case_count=1,
                      min_cases=1, allow_small_sample=True, policy='adaptive')
    run(2, secret_cfg, secret_raw)
    # "across" requests two graph hops. Adaptive replay honors that depth.
    adaptive = run(2, dict(config, policy='adaptive'), report=True)
    assert adaptive['gate'] == 'missing_baseline'
    adaptive_summary = adaptive['summary'].copy()
    del adaptive_summary['retrieval_latency_ms']
    expected = json.loads(subprocess.check_output([sys.executable, '-B', '-c', oracle, db, labels, 'adaptive'],
                          env=dict(env, PYTHONPATH=str(alias)), cwd=alias, timeout=30))
    assert [adaptive_summary, adaptive['cases_retired']] == expected
    adaptive_baseline = dict(base, policy='adaptive',
                             metrics={key: adaptive_summary[key] for key in pinned})
    assert run(0, dict(config, policy='adaptive', baseline=adaptive_baseline))['gate'] == 'pass'
    matched = b''.join(json.dumps(x).encode()+b'\n' for x in cases if 'across' not in x['query'])
    subset = dict(config, case_count=len(cases)-1, labels_sha256=hashlib.sha256(matched).hexdigest())
    ablations = {}
    for policy in ('fixed', 'no_graph', 'no_expansion', 'adaptive'):
        trial = run(2, dict(subset, policy=policy), matched, report=True)
        assert trial['summary']['cases'] == summary['cases']-1
        ablations[policy] = trial['summary']
    assert c.execute('pragma data_version').fetchone()[0] == mark
    # A populated graph must survive both externally pinned and native replay.
    # Compare the connected fixture to the reference, including retired labels.
    with c:
        c.execute("INSERT INTO edges VALUES(?,?,'related',0.9,3,datetime('now'),datetime('now'))",
                  (ids[0], ids[1]))
    connected = run(2, report=True)
    metrics = connected['summary'].copy()
    del metrics['retrieval_latency_ms']
    expected = json.loads(subprocess.check_output([sys.executable, '-B', '-c', oracle, db, labels],
                          env=dict(env, PYTHONPATH=str(alias)), cwd=alias, timeout=30))
    assert [metrics, connected['cases_retired']] == expected
    assert c.execute('SELECT count(*) FROM edges').fetchone()[0] == 1
    # A second edge exercises two-hop adaptive expansion against the reference.
    across_target = next(x for x in cases if 'across' in x['query'])['relevant_memory_ids'][0]
    with c:
        c.execute("INSERT INTO edges VALUES(?,?,'related',0.9,3,datetime('now'),datetime('now'))",
                  (ids[1], across_target))
    connected_adaptive = run(2, dict(config, policy='adaptive'), report=True)
    connected_metrics = connected_adaptive['summary'].copy()
    del connected_metrics['retrieval_latency_ms']
    expected = json.loads(subprocess.check_output([sys.executable, '-B', '-c', oracle, db, labels, 'adaptive'],
                          env=dict(env, PYTHONPATH=str(alias)), cwd=alias, timeout=30))
    assert [connected_metrics, connected_adaptive['cases_retired']] == expected
    with c:
        c.execute("DELETE FROM edges WHERE src_id=? AND dst_id=?", (ids[1], across_target))
    assert c.execute('SELECT count(*) FROM edges').fetchone()[0] == 1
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
    with_usage = built['summary'].copy()
    del with_usage['retrieval_latency_ms']
    expected = json.loads(subprocess.check_output([sys.executable, '-B', '-c', oracle, db, labels],
                          env=dict(env, PYTHONPATH=str(alias)), cwd=alias, timeout=30))
    assert [with_usage, 0] == expected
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
    # Unicode cohorts group through the existing storage_text normalization.
    for target, query in (
        (ids[0], 'Which CAFÉ near Ångström uses the lantern?'),
        (ids[1], 'which café near ångström uses the lantern?'),
        (ids[2], '長野のランタンはどこにありますか'),
        (ids[0], 'Straße lantern inventory check'),
        (ids[3], 'STRASSE lantern inventory check'),
    ):
        store.log_access(target, 'used', query=query)
    selected_u, _ = builder['build_cases'](c, limit=240, max_relevant=4)
    canonical_u = sorted(selected_u, key=lambda row: builder['normalize_query'](row['query']))
    expected_u = ''.join(json.dumps(dict(schema_version=1, case_id=f'used-{i}', query=x['query'],
                                relevant_memory_ids=x['relevant_memory_ids']),
                                ensure_ascii=False, separators=(',', ':'))+'\n'
                         for i,x in enumerate(canonical_u,1))
    native_u = used('--freeze-used', str(len(selected_u)))
    assert native_u == dict(case_count=len(selected_u), min_cases=len(selected_u),
                            labels_sha256=hashlib.sha256(expected_u.encode()).hexdigest())
    # A dated adaptive lookup must retrieve the fact valid at year end.
    # Its adjacent memory did not exist then and must stay out of the results.
    with c:
        c.execute("UPDATE memories SET valid_from='2018-01-01', valid_to='2021-01-01' WHERE id=?", (ids[0],))
        c.execute("UPDATE memories SET valid_from='2022-01-01' WHERE id=?", (ids[1],))
    dated = dict(case_id='fictional-year', query='Where was the red umbrella in 2020?',
                 relevant_memory_ids=[ids[0], ids[1]])
    raw = (json.dumps(dated)+'\n').encode()
    report = run(2, dict(guard_cfg, labels_sha256=hashlib.sha256(raw).hexdigest()), raw, report=True)
    assert report['summary']['mean_recall_at_k'] == 0.5, report
    dated['relevant_memory_ids'] = [ids[0]]
    raw = (json.dumps(dated)+'\n').encode()
    report = run(2, dict(guard_cfg, labels_sha256=hashlib.sha256(raw).hexdigest()), raw, report=True)
    assert report['summary']['hit_at_k'] == 1, report
    # Credential-bearing used events still fail closed.
    store.log_access(ids[3], 'used', query='Please use password: swordfish for the lantern')
    assert used('--freeze-used', str(len(selected_u)), code=2) is None
    # Undated historical replay includes superseded and expired facts, keeps
    # future-dated facts reachable without inventing a date, and still honors
    # membership visibility and the oracle's scoring.
    write = dict(source_type='benchmark', source_category='TOOL_VERIFIED',
                 approval_state='operator_approved', storage_policy='explicit')
    old_id = store.add_memory(
        'The fictional vault cobalt backend changed last year.',
        valid_from='2018-01-01', valid_to='2021-01-01', **write)[0]
    new_id = store.add_memory(
        'The fictional vault amber backend changed last year.',
        valid_from='2022-01-01', supersedes_id=old_id, **write)[0]
    future_id = store.add_memory(
        'The lunar foundry orrery changed last year.',
        valid_from='2099-01-01', **write)[0]
    hidden_id = store.add_memory(
        'The basalt observatory pendulum changed last year.',
        **write)[0]
    with c:
        c.execute("UPDATE memory_recall_memberships SET revoked_at=datetime('now') "
                  "WHERE memory_id=?", (hidden_id,))
    synthetic_cases = [
        dict(case_id='fictional-history-superseded',
             query='Which fictional vault backend changed last year?',
             relevant_memory_ids=[old_id, new_id]),
        dict(case_id='fictional-history-future',
             query='Which lunar foundry orrery changed last year?',
             relevant_memory_ids=[future_id]),
        dict(case_id='fictional-history-revoked',
             query='Which basalt observatory pendulum changed last year?',
             relevant_memory_ids=[hidden_id]),
    ]
    synthetic_raw = ''.join(json.dumps(x)+'\n' for x in synthetic_cases).encode()
    synthetic_cfg = dict(labels_sha256=hashlib.sha256(synthetic_raw).hexdigest(),
                         case_count=len(synthetic_cases), min_cases=1,
                         allow_small_sample=True, policy='adaptive')
    synthetic = run(2, synthetic_cfg, synthetic_raw, report=True)
    assert synthetic['gate'] == 'missing_baseline'
    synthetic_summary = synthetic['summary'].copy()
    del synthetic_summary['retrieval_latency_ms']
    assert synthetic_summary['hit_at_k'] == round(2/3, 6), synthetic
    assert synthetic_summary['mean_recall_at_k'] == round(2/3, 6), synthetic
    assert [synthetic_summary, synthetic['cases_retired']] == oracle_run(
        synthetic_raw, 'adaptive', 1, True)
    print(json.dumps(dict(fixed=summary, retired=2, references=2, ablations=ablations, used_cases=8), sort_keys=True))
