"""Paired warm JSON-line retrieval; same disposable v34 snapshot per worker."""
import hashlib
import json
import os
from pathlib import Path
import select
import sqlite3
import statistics
import subprocess
import sys
import tempfile
import time
from reader import ROOT, add, isolate, _cortex_modules
from paired import max_peak, docs, queries, cases, fixture


def oracle(path):
    store = isolate(str(path.parent))(path)
    try:
        retriever = _cortex_modules()[1](store,semantic_weight=0.0,semantic_pool=1,
                                        semantic_model_id=None,semantic_floor=0.0)
        retriever.density_budget_enabled = False
        for line in sys.stdin:
            hits = retriever.search(line.rstrip('\n'),limit=10,token_budget=1000000,graph_depth=0)
            print(json.dumps([dict(id=h.memory['id'],score=h.score,cost=h.estimated_tokens)
                              for h in hits]),flush=True)
    finally:
        store.close()


def trial(name, folder, ids, source, workload=queries):
    path = folder.resolve()/'worker.db'
    with sqlite3.connect(path) as dest:
        source.backup(dest)
    dest.close()
    path.chmod(0o600)
    native = name=='blood'
    cmd = [ROOT/'cortex-bin','--rank-lines',path] if native else [sys.executable,'-B',Path(__file__).resolve(),path]
    env = dict(PATH='' if native else os.environ['PATH'],HOME=str(folder),HERMES_HOME=str(folder),
               CORTEX_HOME=str(folder),CORTEX_DB=str(path),TMPDIR=str(folder),CORTEX_LIVE_DISCOVERY='0',
               CORTEX_SRC=os.environ['CORTEX_SRC'],HF_HUB_OFFLINE='1',PYTHONHASHSEED='0')
    times, results, costs, scores = [],[],[],[]
    start = time.perf_counter()
    with subprocess.Popen(cmd,cwd=folder,env=env,text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        try:
            for i,q in enumerate(workload[:1]+workload):
                p.stdin.write(q+'\n')
                p.stdin.flush()
                if not select.select([p.stdout],[],[],15)[0]:
                    raise TimeoutError(name)
                output = p.stdout.readline()
                elapsed = (time.perf_counter()-start)*1000
                hits = json.loads(output)
                if not i:
                    cold = elapsed
                else:
                    times.append(elapsed)
                    results.append([ids.index(h['id']) for h in hits])
                    costs.append([h['cost'] for h in hits])
                    scores.append([h['score'] for h in hits])
                start = time.perf_counter()
            p.stdin.close()
            # Reap this worker only. RUSAGE_CHILDREN could include earlier arms.
            deadline = time.monotonic()+10
            while True:
                pid, status, usage = os.wait4(p.pid, os.WNOHANG)
                if pid:
                    p.returncode = os.waitstatus_to_exitcode(status)
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError(name)
                time.sleep(0.005)
            assert p.returncode == 0
            rss = usage.ru_maxrss / (1024 if sys.platform=='darwin' else 1) or None
        finally:
            if p.poll() is None:
                p.kill()
    return dict(name=name,first_ms=cold,ms=times,peak_kib=rss,results=results,costs=costs,scores=scores)


def measure():
    with tempfile.TemporaryDirectory() as tmp:
        s = isolate(tmp)(Path(tmp)/'source.db')
        runs = []
        try:
            ids = [add(s,d) for d in docs]
            for name in ('python','blood','blood','python')*2:
                with tempfile.TemporaryDirectory(dir=tmp) as d:
                    runs.append(trial(name,Path(d),ids,s._conn))
        finally:
            s.close()
    reference = runs[0]
    assert all(r['results']==reference['results'] and r['costs']==reference['costs'] for r in runs)
    summary = {}
    for name in ('blood','python'):
        arm = [r for r in runs if r['name']==name]
        times = sorted(t for r in arm for t in r['ms'])
        summary[name] = dict(median_ms=statistics.median(times),p95_ms=times[(95*len(times)-1)//100],
                             first_ms=statistics.median(r['first_ms'] for r in arm),
                             peak_kib=max_peak(r['peak_kib'] for r in arm))
    summary['max_score_delta'] = max(abs(x-y) for r in runs for a,b in zip(r['scores'],reference['scores'])
                                     for x,y in zip(a,b))
    assert summary['max_score_delta'] < 1e-5, summary
    summary['correct'] = {kind:sum(not row if kind=='absent' else row[:1]==[c['expected']]
        for row,c in zip(reference['results'],cases) if c['kind']==kind) for kind in sorted({c['kind'] for c in cases})}
    return dict(summary=summary,fixture_sha256=hashlib.sha256(fixture).hexdigest(),
                binary_sha256=hashlib.sha256((ROOT/'cortex-bin').read_bytes()).hexdigest(),runs=runs)


if __name__=='__main__':
    if len(sys.argv)>1:
        oracle(Path(sys.argv[1]))
    else:
        print(json.dumps(measure()))
