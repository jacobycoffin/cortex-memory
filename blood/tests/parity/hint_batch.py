"""Hold the Python worker busy while scheduling bursts, then compare actual drain results."""
from reader import ROOT, Path, add, isolate, tempfile, subprocess, json
import threading
import random


def hint(session,query,demand=False,**changes):
    return dict(dict(session=session, query=query, demand=demand, limit=6, token_budget=700, graph_depth=1), **changes)


with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    from _cortex_bench_src.prefetch_service import PrefetchService
    path = Path(home)/'hint.db'
    store = Store(path)
    path.chmod(0o600)
    add(store, 'The violet lantern hangs in a cabin.')
    add(store, 'The second cabin has an amber roof.')
    rng = random.Random(338)
    samples = [hint('a','amber'), hint('b','violet'), hint('c','absent'), hint('b','violet',True),
               hint('a','cabin'), hint('c','absent',graph_depth=2), hint('d',' '), hint('d','x'*4097),
               hint('d','violet',limit=-1), hint('a','amber',token_budget=4001), hint('b','violet',graph_depth=3),
               hint('z','cabin',True,graph_depth=0,limit=20,token_budget=4000)]
    command = [ROOT/'cortex-bin','--hint-batch',path]
    env = dict(HOME=home, PATH='')
    total = 0
    for capacity in (0, 2, 4, 129):
        for burst in [samples, samples[:4], [], rng.choices(samples,k=80)]:
            active, release = threading.Event(), threading.Event()
            actual = []
            def compute(query, options):
                if query == 'barrier':
                    active.set()
                    assert release.wait(5)
                    return None
                value = len(store.fts_search(query))
                actual.append(value)
                return value
            service = PrefetchService(lambda:(compute,None),store.retrieval_revision,capacity=capacity)
            try:
                assert service.submit('gate','barrier',{}) and active.wait(5)
                jobs, accepted = [], []
                for item in burst:
                    opts = {key:item[key] for key in ('limit','graph_depth','token_budget')}
                    job, hit = service._enqueue(item['session'],item['query'],opts,demand=item['demand'])
                    assert not hit
                    jobs.append(job)
                    accepted.append(job is not None)
                stats = service.stats()
                order = [next(i for i,v in enumerate(jobs) if v is job) for job in service._pending.values()]
                release.set()
                assert service.wait_idle() and service.stats()['failed']==0
                expected = dict(accepted=accepted,order=order,counts=actual,queued=stats['queued']-1,
                                replaced=stats['replaced'],dropped=stats['dropped'],deduplicated=stats['deduplicated'])
            finally:
                release.set()
                service.close()
            assert len(actual)==len(order)
            before = store._conn.execute('pragma data_version').fetchone()[0]
            raw = subprocess.check_output(command, input=json.dumps(dict(capacity=capacity,hints=burst)),text=True,env=env,timeout=6)
            assert json.loads(raw)==expected, (capacity, raw, expected)
            assert before == store._conn.execute('pragma data_version').fetchone()[0]
            total += 1
    for unsafe in [hint('a','password='+'x'*32),hint('','violet')]:
        p = subprocess.run(command,input=json.dumps(dict(capacity=2,hints=[unsafe])),text=True,capture_output=True,env=env,timeout=6)
        assert p.returncode==1 and not p.stdout
    store.close()
    print(total, 'paired blocked-worker bursts, actual FTS counts, demand priority, replacement and capacity passed')
