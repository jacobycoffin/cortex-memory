"""Synthetic repeat-use, duplicate-source and near-miss consistency across recall surfaces."""
import json
import math
import subprocess
import tempfile
from pathlib import Path
from reader import ROOT, isolate

with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve()
    Store = isolate(str(home))
    from _cortex_bench_src import near_miss
    db = home / 'recall.db'
    store = Store(db)
    db.chmod(0o600)
    c = store._conn
    binary = ROOT / 'cortex-bin'
    base_env = dict(PATH='', HOME=str(home))
    ids = []

    def add(text, **kwargs):
        uid, created = store.add_memory(
            text, source_type='benchmark', source_category='TOOL_VERIFIED',
            approval_state='operator_approved', storage_policy='explicit', **kwargs)
        assert created
        ids.append(uid)
        return uid

    used_many = add('The tungsten caliper measures amber gears in the workshop.')
    used_once = add('The tungsten caliper measures cobalt gears in the workshop.')
    plain = add('The tungsten caliper measures indigo gears in the workshop.')
    grouped = [add(f'The quasar relay uses {metal} coils.', source_ref=f'Vault/Relay.md#{i}')
               for i, metal in enumerate(('copper', 'silver', 'gold'))]
    near_a = add('The nebula valve seals during the amber cycle inside the northern chamber.')
    near_b = add('The nebula valve seals during the amber cycle inside the northern chamber today.')
    pair_a = add('The pulsar valve pulsar valve opens at port 8100 during the amber shift.')
    pair_b = add('The pulsar mechanism opens at port 8100 during the cobalt shift.')
    c.commit()

    def cli_search(query):
        proc = subprocess.run([str(binary), '--db', str(db), 'search', query],
                              env=base_env, capture_output=True, text=True, timeout=10)
        assert proc.returncode == 0 and not proc.stderr, (query, proc.returncode, proc.stderr)
        return json.loads(proc.stdout)

    def mcp_search(query):
        env = dict(base_env, CORTEX_BLOOD_DB=str(db), CORTEX_BLOOD_WRITES='no')
        proc = subprocess.Popen([str(binary), '--mcp'], stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, text=True, env=env)
        try:
            def rpc(method, **params):
                proc.stdin.write(json.dumps(dict(jsonrpc='2.0', id=1, method=method,
                                                 params=params)) + '\n')
                proc.stdin.flush()
                line = proc.stdout.readline()
                assert line, proc.poll()
                return json.loads(line)
            assert 'result' in rpc('initialize')
            result = rpc('tools/call', name='memory_search', arguments=dict(query=query))['result']
            assert not result['isError'], result
            return json.loads(result['content'][0]['text'])['results']
        finally:
            proc.stdin.close()
            assert proc.wait(timeout=5) == 0

    def attention_ids(query):
        request = dict(query=query, as_of='', task='', selection='diverse', limit=6, budget=900,
                       weight=0.0, floor=0.60, neighbors=20, depth=1, threshold=0.16,
                       skip=False, suppress_preferences=False)
        frame = dict(op='get', timeout_ms=5000, ttl_ms=45000, request=request)
        proc = subprocess.run([str(binary), '--attention', str(db)],
                              input=json.dumps(frame) + '\n', env=base_env,
                              capture_output=True, text=True, timeout=10)
        assert proc.returncode == 0 and not proc.stderr, (query, proc.returncode, proc.stderr)
        result = json.loads(proc.stdout.strip().splitlines()[-1])
        assert result.get('state') == 'fresh', result
        return [row['id'] for row in result['rows']]

    hermes_config = dict(top_k=6, token_budget=700, memory_receipts=False,
                         memory_feedback_hint=False, memory_receipt_url='',
                         cross_session_continuity=False, auto_capture=False,
                         background_preload=False, query_cache_ttl_seconds=0,
                         primary_memory=True, include_profile=False)
    session = [0]

    def hermes_ids(query):
        session[0] += 1
        env = dict(base_env, CORTEX_BLOOD_WRITES='yes', CORTEX_BLOOD_CHANNEL='private',
                   CORTEX_BLOOD_SESSION=f'consistency{session[0]}')
        payload = json.dumps(hermes_config) + '\n' + json.dumps(['search', query, '']) + '\n'
        proc = subprocess.run([str(binary), '--hermes-host', str(db)], input=payload,
                              env=env, capture_output=True, text=True, timeout=10)
        assert proc.returncode == 0 and not proc.stderr, (query, proc.returncode, proc.stderr)
        lines = proc.stdout.splitlines()
        assert lines and lines[0] == 'true', lines[:2]
        decoded = json.loads(lines[1]) if len(lines) > 1 else None
        context = decoded if isinstance(decoded, str) else ''
        found = []
        for line in context.splitlines():
            if not line.startswith('- ['):
                continue
            prefix = line[3:11]
            matches = [uid for uid in ids if uid.startswith(prefix)]
            assert len(matches) == 1, (line, matches)
            found.append(matches[0])
        return found

    try:
        # Repeat use: only recorded 'used' events add the log-scaled boost, capped at 0.09.
        query = 'tungsten caliper'
        before = {row['id']: row['score'] for row in cli_search(query)}
        assert set(before) >= {used_many, used_once, plain}, before
        with c:
            c.executemany("INSERT INTO access_log(memory_id,event,created_at) "
                          "VALUES(?,'used',datetime('now'))",
                          [(used_many,)] * 50 + [(used_once,)])
        rows = cli_search(query)
        after = {row['id']: row['score'] for row in rows}
        many_boost = min(0.09, 0.03 * math.log(1 + 50))
        once_boost = min(0.09, 0.03 * math.log(1 + 1))
        assert abs((after[used_many] - before[used_many]) - many_boost) < 3e-5, (before, after)
        assert abs((after[used_once] - before[used_once]) - once_boost) < 3e-5, (before, after)
        assert abs(after[plain] - before[plain]) < 3e-5, (before, after)
        cli_ids = [row['id'] for row in rows]
        assert cli_ids[:3] == [used_many, used_once, plain], cli_ids
        mcp_ids = [row['id'] for row in mcp_search(query)]
        attention = attention_ids(query)
        hermes = hermes_ids(query)
        assert mcp_ids == attention == hermes == cli_ids, (cli_ids, mcp_ids, attention, hermes)

        # Personal ranking must remain opt-in, reversible and scoped.
        def profile(name, expected=0):
            proc = subprocess.run([binary, '--recall-profile', db, name],
                                  env=base_env, capture_output=True, timeout=10)
            assert proc.returncode == expected and not proc.stderr
        profile('unknown', 2)
        profile('personal-v1')
        tuned = cli_search(query)
        assert tuned[0]['id'] == used_many and tuned[0]['score'] > after[used_many]
        order = [row['id'] for row in tuned]
        assert order == [row['id'] for row in mcp_search(query)] == hermes_ids(query)
        profile('personal-wide-v1')
        assert c.execute("SELECT value FROM meta WHERE key='blood_recall_profile'").fetchone()[0] == 'personal-wide-v1'
        assert [row['id'] for row in cli_search(query)] == order
        assert order == [row['id'] for row in mcp_search(query)] == hermes_ids(query)
        with c:
            c.execute("UPDATE memories SET scope_json=? WHERE id=?", (json.dumps({'channel':'other'}),used_many))
        assert used_many not in [row['id'] for row in cli_search(query)]
        assert used_many not in hermes_ids(query)
        with c:
            c.execute("UPDATE memories SET scope_json='{}' WHERE id=?", (used_many,))
        profile('standard')
        restored = {row['id']:row['score'] for row in cli_search(query)}
        assert abs(restored[used_many] - after[used_many]) < 3e-5

        # Other valid hits can fill the remaining slots. Compare the
        # selected source group and near duplicates on every surface.
        for query, members, count in [
                ('quasar relay', set(grouped), 2),
                ('nebula valve', {near_a, near_b}, 1)]:
            def matching(items):
                return [uid for uid in items if uid in members]
            cli_ids = matching(row['id'] for row in cli_search(query))
            assert len(cli_ids) == count, (query, cli_ids)
            assert matching(row['id'] for row in mcp_search(query)) == cli_ids
            assert matching(attention_ids(query)) == cli_ids
            assert matching(hermes_ids(query)) == cli_ids

        # A recorded near-miss pair drops only the weaker selected member.
        query = 'pulsar valve'
        baseline = [row for row in cli_search(query) if row['id'] in {pair_a, pair_b}]
        assert len(baseline) == 2, baseline
        stronger = max(baseline, key=lambda row: (row['score'], row['id']))['id']
        assert near_miss.record(store, pair_a, pair_b)
        cli_ids = [row['id'] for row in cli_search(query)
                   if row['id'] in {pair_a, pair_b}]
        assert cli_ids == [stronger], (baseline, cli_ids)
        mcp_ids = [row['id'] for row in mcp_search(query) if row['id'] in {pair_a, pair_b}]
        attention = [uid for uid in attention_ids(query) if uid in {pair_a, pair_b}]
        hermes = [uid for uid in hermes_ids(query) if uid in {pair_a, pair_b}]
        assert mcp_ids == attention == hermes == cli_ids, (cli_ids, mcp_ids, attention, hermes)
    finally:
        store.close()
    print('PASS: recall consistency on repeat use and duplicates')
