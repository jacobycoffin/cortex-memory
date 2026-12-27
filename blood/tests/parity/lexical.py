"""Compare native lexical recall JSON with the pinned Rust CLI on disposable fixtures."""
from reader import ROOT, Path, isolate, add, tempfile, subprocess, json
import os
import shutil
import sqlite3


def invoke(exe, args, env):
    return subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=8,
                          env=env)


def env_for(home, extra=None):
    env = {'HOME': str(home), 'PATH': ''}
    if extra:
        env.update(extra)
    return env


def check(args, code, home, extra=None):
    """Both CLIs must return code and equal JSON stdout, with no stderr on JSON paths."""
    outputs = []
    for exe in [os.environ['ORACLE'], ROOT / 'cortex-bin']:
        p = invoke(exe, args, env_for(home, extra))
        assert p.returncode == code, (exe, args, p.returncode, p.stdout, p.stderr)
        assert p.stderr == '', (exe, args, p.stderr)
        outputs.append(json.loads(p.stdout))
    assert outputs[0] == outputs[1], (args, outputs)
    return outputs[0]


def check_usage(args, home):
    outputs = []
    for exe in [os.environ['ORACLE'], ROOT / 'cortex-bin']:
        p = invoke(exe, args, env_for(home))
        assert p.returncode == 2 and p.stdout == '', (exe, args, p.returncode, p.stdout)
        outputs.append(p.stderr)
    assert outputs[0] == outputs[1], (args, outputs)


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    home = Path(tmp)
    db = home / 'lexical.db'

    # Missing files are never created, and store open precedes tokenization.
    missing = home / 'missing.db'
    obj = check(['--db', str(missing), 'recall', 'tiles', '--json'], 3, home)
    assert obj['memories'] is None and obj['count'] is None
    assert obj['note'] == 'unreadable: database file does not exist: ' + str(missing)
    assert not missing.exists()
    obj = check(['--db', str(missing), 'recall', '...', '--json'], 3, home)
    assert obj['note'].startswith('unreadable: database file does not exist:')
    assert not missing.exists()
    nested = home / 'absent-parent' / 'missing.db'
    obj = check(['--db', str(nested), 'recall', 'tiles', '--json'], 3, home)
    assert obj['note'] == 'unreadable: database file does not exist: ' + str(nested)
    assert not nested.parent.exists()

    # A corrupt file and an empty SQLite database have distinct Rust errors.
    corrupt = home / 'corrupt.db'
    corrupt.write_bytes(b'invalid sqlite fixture' * 400)
    corrupt.chmod(0o600)
    check(['--db', str(corrupt), 'recall', 'tiles', '--json'], 3, home)
    empty = home / 'empty.db'
    sqlite3.connect(empty).close()
    empty.chmod(0o600)
    obj = check(['--db', str(empty), 'recall', 'tiles', '--json'], 3, home)
    assert obj['note'] == 'not a cortex database: missing meta, memories, usage_records, access_log, sleep_runs'

    store = Store(db)
    db.chmod(0o600)
    try:
        first = add(store, 'The first step is to sort the blue tiles.')
        cold = add(store, 'Keep spare green tiles beside the door.')
        quoted = add(store, 'Quotes " and backslash \\ and newline\nand café — naïve and 42 items.')
        apostrophe = add(store, "The inventor's umbrella is copper.")
        archived = add(store, 'Archived secret deploy plan with tiles.')
        obsidian = add(store, 'Obsidian lantern beside the river.')
        trunc = add(store, 'Truncation probe alpha.')
        dropped = add(store, 'Dropped shadow probe.')
        harbor = [add(store, 'Harbor lantern number %d.' % i) for i in range(8)]
        conn = store._conn
        conn.execute("UPDATE memories SET state='archived' WHERE id=?", (archived,))
        conn.execute("UPDATE memories SET state='cold' WHERE id=?", (cold,))
        conn.execute("UPDATE memories SET kind='procedure' WHERE id=?", (first,))
        # An unrecognized state is not active or cold, so lexical recall excludes it too.
        conn.execute("UPDATE memories SET state='quarantined' WHERE id=?", (apostrophe,))
        conn.commit()

        # Zero, one and multiple hits; archived/quarantined rows are excluded.
        obj = check(['--db', str(db), 'recall', 'deploy', '--json'], 1, home)
        assert obj == {'schema_version': 1, 'query': 'deploy', 'ranker': 'lexical',
                       'memories': [], 'count': 0, 'note': 'no match'}
        obj = check(['--db', str(db), 'recall', 'obsidian', '--json'], 0, home)
        assert obj['count'] == 1 and obj['memories'][0]['id'] == obsidian
        assert obj['memories'][0]['kind'] == 'semantic'
        assert obj['memories'][0]['note'] == 'lexical read model; semantic fusion stays in the Python retriever'
        assert list(obj['memories'][0]['why'].keys()) == ['wording match']
        obj = check(['--db', str(db), 'recall', 'tiles', '--json'], 0, home)
        assert obj['count'] == 2 and {h['id'] for h in obj['memories']} == {first, cold}
        assert archived not in {h['id'] for h in obj['memories']}
        obj = check(['--db', str(db), 'recall', 'umbrella', '--json'], 1, home)
        assert obj['memories'] == [] and obj['count'] == 0
        obj = check(['--db', str(db), 'recall', 'archived', '--json'], 1, home)
        assert obj['memories'] == [] and obj['count'] == 0

        # Case folding, Unicode tokenization, digits and punctuation splitting.
        for query in ['TILES', 'café', 'naïve', 'café — naïve', '42', 'tiles_and',
                      "inventor's", 'say "hello"', 'Quotes', 'backslash']:
            check(['--db', str(db), 'recall', query, '--json'], 0 if query in
                  ('TILES', 'café', 'naïve', 'café — naïve', '42', 'Quotes', 'backslash') else 1, home)

        # Injection-shaped and punctuation-only queries stay quoted or exit 2 safely.
        for query in ['" OR 1=1 --', 'NEAR(tiles)', 'tiles OR archived', "' OR '1'='1"]:
            check(['--db', str(db), 'recall', query, '--json'], 1, home)
        for query in ['', '...', '....', '—', '!!! ?', '*']:
            obj = check(['--db', str(db), 'recall', query, '--json'], 2, home)
            assert obj['note'] == 'no fts tokens'
            assert obj['memories'] is None and obj['count'] is None
        obj = check(['--db', str(db), 'recall', '--json', '--', '---'], 2, home)
        assert obj['note'] == 'no fts tokens'
        check(['--db', str(db), 'recall', '--json', '--', '-tiles'], 0, home)

        # Limits: default is 6, explicit limits truncate, invalid limits are usage errors.
        assert len(harbor) == 8
        obj = check(['--db', str(db), 'recall', 'harbor', '--json'], 0, home)
        assert obj['count'] == 6 == len(obj['memories'])
        for limit, expected in [(1, 1), (2, 2), (6, 6), (10, 8), (100, 8)]:
            obj = check(['--db', str(db), 'recall', 'harbor', '--json', '--limit', str(limit)], 0, home)
            assert obj['count'] == expected == len(obj['memories'])
        check(['--db', str(db), 'recall', 'harbor', '--json', '--limit', '+2'], 0, home)

        # Usage errors match Rust stderr exactly.
        for args in [
            ['--db', str(db), 'recall', 'tiles'],
            ['--db', str(db), 'recall'],
            ['--db', str(db), 'recall', '--json'],
            ['--db', str(db), 'recall', 'tiles', 'extra', '--json'],
            ['--db', str(db), 'recall', 'tiles', '--json', '--limit', '0'],
            ['--db', str(db), 'recall', 'tiles', '--json', '--limit', '-1'],
            ['--db', str(db), 'recall', 'tiles', '--json', '--limit', 'abc'],
            ['--db', str(db), 'recall', 'tiles', '--json', '--limit'],
            ['--db', str(db), 'recall', 'tiles', '--json', '--kind', 'semantic'],
            ['--db', str(db), 'recall', 'tiles', '--json', '--nope'],
            ['--db', str(db), 'recall', 'tiles', '--json', '--db', str(db)],
        ]:
            check_usage(args, home)

        # Default database resolution: CORTEX_DB, then HERMES_HOME/cortex, then ~/.hermes,
        # including a profile HERMES_HOME falling back to the shared brain.
        check(['recall', 'tiles', '--json'], 0, home, {'CORTEX_DB': str(db)})
        home2 = home / 'home2'
        shared = home2 / '.hermes' / 'cortex' / 'cortex.db'
        shared.parent.mkdir(parents=True)
        second = Store(shared)
        shared.chmod(0o600)
        try:
            add(second, 'Profile fallback beacon.')
        finally:
            second.close()
        check(['recall', 'beacon', '--json'], 0, home2)
        profile = home2 / 'profiles' / 'teknium'
        profile.mkdir(parents=True)
        check(['recall', 'beacon', '--json'], 0, home2, {'HERMES_HOME': str(profile)})

        # Breakdown table present: latest row wins, collapse/sum/top-four/drop sharp keys.
        conn.execute(
            "CREATE TABLE recall_score_breakdown(task_id TEXT NOT NULL, rank INTEGER NOT NULL, "
            "memory_id TEXT NOT NULL, score REAL NOT NULL, components_json TEXT NOT NULL DEFAULT '{}', "
            "created_at TEXT NOT NULL)"
        )
        conn.execute(
            "INSERT INTO recall_score_breakdown VALUES('t',1,?,0.4,?,'2026-01-01')",
            (first, '{"semantic":0.18,"shadow_score":5}'),
        )
        conn.execute(
            "INSERT INTO recall_score_breakdown VALUES('t',1,?,0.9,?,'2026-02-01')",
            (first, '{"semantic":0.2,"lexical":0.1,"usage":0.09,"recency":0.06,'
                    '"trust":0.01,"shadow_score":5,"shadow_score_delta":1,"ignored":"nope"}'),
        )
        conn.execute(
            "INSERT INTO recall_score_breakdown VALUES('t',1,?,0.1,?,'2026-02-01')",
            (cold, 'not json'),
        )
        conn.execute(
            "INSERT INTO recall_score_breakdown VALUES('t',1,?,0.1,?,'2026-02-01')",
            (trunc, '{"usage":0.5,"recency":0.5,"trust":0.5,"importance":0.5,'
                    '"confidence":0.5,"shadow_score":2}'),
        )
        conn.execute(
            "INSERT INTO recall_score_breakdown VALUES('t',1,?,0.1,?,'2026-02-01')",
            (dropped, '{"shadow_score":5,"shadow_score_delta":1}'),
        )
        conn.commit()
        obj = check(['--db', str(db), 'recall', 'tiles', '--json'], 0, home)
        by_id = {h['id']: h for h in obj['memories']}
        assert by_id[first]['note'] == 'why is the last recorded breakdown, not the lexical score'
        assert by_id[first]['why'] == {'past usefulness': 0.09, 'recency': 0.06,
                                       'trust': 0.01, 'wording match': 0.3}
        assert by_id[cold]['note'].startswith('why is the last recorded breakdown')
        assert by_id[cold]['why'] == {}
        obj = check(['--db', str(db), 'recall', 'truncation', '--json'], 0, home)
        assert obj['memories'][0]['why'] == {'confidence': 0.5, 'importance': 0.5,
                                             'past usefulness': 0.5, 'recency': 0.5}
        obj = check(['--db', str(db), 'recall', 'dropped', '--json'], 0, home)
        assert obj['memories'][0]['why'] == {}
        assert obj['memories'][0]['note'] == 'why is the last recorded breakdown, not the lexical score'
        for hit in obj['memories']:
            assert not any('shadow' in key for key in hit['why'])

        # Symlink is refused by the shared private path guard (stronger than the oracle).
        alias = home / 'lexical.alias'
        alias.symlink_to(db)
        p = invoke(ROOT / 'cortex-bin', ['--db', str(alias), 'recall', 'tiles', '--json'], env_for(home))
        assert p.returncode == 3 and json.loads(p.stdout)['note'].startswith('unreadable:')
    finally:
        store.close()

    # Missing memory_fts is reported after required tables; tokenization still comes first.
    nofts = home / 'nofts.db'
    with sqlite3.connect(db) as source, sqlite3.connect(nofts) as target:
        source.backup(target)
        target.execute('DROP TABLE memory_fts')
        target.commit()
    nofts.chmod(0o600)
    obj = check(['--db', str(nofts), 'recall', 'tiles', '--json'], 3, home)
    assert obj['note'] == 'memory_fts is missing'
    obj = check(['--db', str(nofts), 'recall', '...', '--json'], 2, home)
    assert obj['note'] == 'no fts tokens'

    print('lexical recall parity: zero/one/multiple hits, limits, injection, exclusions, '
          'breakdown, defaults, missing/corrupt/no-fts stores, usage and private path PASS')
