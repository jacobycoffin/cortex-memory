"""Compare actual store counts, FTS lookups and both cache policies offline."""
from types import SimpleNamespace
from unittest.mock import patch
import select
from reader import ROOT, Path, add, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    from _cortex_bench_src import precompute, preload
    path = Path(home)/'memo.db'
    store = Store(path)
    path.chmod(0o600)
    add(store, 'A violet lantern illuminates the cabin.')
    memo = precompute.Precompute()
    cache = preload.RecallCache(max_entries=2)
    steps = 0
    clock = SimpleNamespace(monotonic=lambda: tick)
    command = [ROOT/'cortex-bin', '--warm-counts', path]
    env = dict(PATH='', HOME=home, HERMES_HOME=home)
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, env=env) as proc, patch.object(precompute, 'time', clock), patch.object(preload, 'time', clock):
        def step(t, op, query=''):
            global tick, steps
            tick = t
            before = store._conn.execute('pragma data_version').fetchone()[0]
            rev = precompute.revision_of(store)
            assert rev is not None
            def total():
                return store._conn.execute('select count(*) from memories').fetchone()[0]
            if op == 'clear':
                memo.clear()
                cache.clear()
                value = -1
            elif op == 'prime':
                value = total()
                memo.prime('count', value, revision=rev)
            elif op == 'count':
                value = memo.get('count', total, revision=rev)
            else:
                key = cache.key(query, {}, ())
                value = cache.search(key, store.retrieval_revision, lambda: len(store.fts_search(query)), speculative=op=='warm')
            m, c = memo.stats(), cache.stats()
            expected = [value, m['hits'], m['misses'], m['keys'], c['hits'], c['misses'], c['preload_hits'], c['entries']]
            proc.stdin.write(json.dumps(dict(tick=t,op=op,query=query))+'\n')
            proc.stdin.flush()
            assert select.select([proc.stdout], [], [], 5)[0]
            raw = proc.stdout.readline()
            assert raw and json.loads(raw) == expected, (t, op, query, raw, expected)
            assert store._conn.execute('pragma data_version').fetchone()[0] == before
            steps += 1
            return value
        step(0,'count')
        step(30,'count')
        step(31,'count')
        step(32,'prime')
        step(33,'count')
        step(33,'warm','violet')
        step(34,'warm','violet')
        assert step(77,'search','violet') == 1
        step(78,'search','violet')
        step(78,'warm','cabin')
        step(79,'search','violet')
        step(80,'search','absent')
        step(81,'search','cabin')
        step(82,'count')
        add(store, 'Another violet cabin is beside the lake.')
        assert step(83,'count') == step(83,'search','cabin') == 2
        step(84,'clear')
        step(84,'search','cabin')
        step(84,'count')
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0
    for ops in [[(1,'unknown','')],[(1,'warm','password='+'x'*32)],[(1,'count',''),(0,'count','')]]:
        data = ''.join(json.dumps(dict(tick=t,op=o,query=q))+'\n' for t,o,q in ops)
        p = subprocess.run(command, input=data, capture_output=True, text=True, env=env, timeout=5)
        assert p.returncode == 1 and len(p.stdout.splitlines()) == len(ops)-1
    store.close()
    print(steps, 'paired count and FTS cache steps; revision, eviction, TTL, prime, clear and refusal passed')
