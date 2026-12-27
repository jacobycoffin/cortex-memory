"""Linux synthetic diagnostic, not a parity gate. Run under Python -B."""
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
fixture = (ROOT/'fixture.json').read_bytes()
data = json.loads(fixture)
docs, cases = data['documents'], data['queries']
queries = [c['query'] for c in cases]


def max_peak(values):
    return max((value for value in values if value is not None), default=None)


def peak(pid):
    # Do not substitute instantaneous RSS for a Linux high-water mark.
    if sys.platform == 'darwin':
        return None
    return int(next(l.split()[1] for l in Path(f'/proc/{pid}/status').read_text().splitlines() if l.startswith('VmHWM:')))


def native(folder):
    env = dict(PATH=str(folder), HOME=str(folder), CORTEX_BLOOD_LOG=str(folder/'test.log'),
               CORTEX_BLOOD_SCOPE='lab', CORTEX_BLOOD_WRITES='yes')
    with subprocess.Popen([ROOT/'cortex-bin','--mcp'],env=env,stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,text=True) as proc:
        def call(name,**fields):
            req = dict(jsonrpc='2.0',method='tools/call',id=1,params=dict(name=name, arguments=fields))
            proc.stdin.write(json.dumps(req)+'\n')
            proc.stdin.flush()
            response = json.loads(proc.stdout.readline())['result']
            assert not response.get('isError'),response
            return response['content']
        start = time.perf_counter()
        for i,doc in enumerate(docs):
            call('memory_change',operation='remember',uid=str(i),value=doc)
        writes = (time.perf_counter()-start)*1000
        times, results = [],[]
        for q in queries:
            start = time.perf_counter()
            rows = call('memory_search',query=q)
            times.append((time.perf_counter()-start)*1000)
            results.append([json.loads(r['text'])['text'] for r in rows])
        rss = peak(proc.pid)
        proc.stdin.close()
        assert proc.wait(timeout=5) == 0
        return dict(results=results,query_ms=times,write_ms=writes,peak_kib=rss)


def trial(name):
    folder = Path(os.environ['HOME'])
    if name == 'blood':
        r = native(folder)
    else:
        sys.path.insert(0,str(ROOT))
        from python_arm import run
        r = run(folder,docs,queries)
        r['peak_kib'] = peak(os.getpid())
    r['ids'] = [[docs.index(text) for text in row] for row in r.pop('results')]
    assert len(r['ids']) == len(r['query_ms']) == len(cases)
    return r


def measure():
    ref = os.environ['CORTEX_SRC']
    sha = subprocess.check_output(['git','-C',ref,'rev-parse','HEAD'],text=True).strip()
    assert sha == 'd084c8c95cda32f751a461fd72f43150e3ccfbcd'
    runs = {'blood':[], 'python':[]}
    for name in ('python','blood','blood','python')*2:
        with tempfile.TemporaryDirectory() as d:
            env = dict(PATH=os.environ['PATH'], HOME=d, HERMES_HOME=d, CORTEX_HOME=d,
                       CORTEX_DB=d+'/test.db', TMPDIR=d, CORTEX_LIVE_DISCOVERY='0',
                       CORTEX_SRC=ref, HF_HUB_OFFLINE='1', PYTHONHASHSEED='0')
            out = subprocess.check_output([sys.executable,'-B',__file__,name],env=env,cwd=d,timeout=120)
            runs[name].append(json.loads(out.splitlines()[-1]))
    summary = {}
    for name,items in runs.items():
        times = sorted(t for r in items for t in r['query_ms'])
        stats = dict(median_ms=statistics.median(times),p95_ms=times[(95*len(times)-1)//100],
                     peak_kib=max_peak(r['peak_kib'] for r in items),
                     median_write_ms=statistics.median(r['write_ms'] for r in items))
        for kind in sorted({c['kind'] for c in cases}):
            stats[kind] = [sum((not row if kind=='absent' else c['expected'] in row[:1])
                               for c,row in zip(cases,r['ids']) if c['kind']==kind) for r in items]
        summary[name] = stats
    return dict(oracle=sha,binary_sha256=hashlib.sha256((ROOT/'cortex-bin').read_bytes()).hexdigest(),
                fixture_sha256=hashlib.sha256(fixture).hexdigest(),counts={k:sum(c['kind']==k for c in cases) for k in sorted({c['kind'] for c in cases})},summary=summary,runs=runs)


if __name__ == '__main__':
    print(json.dumps(trial(sys.argv[1]) if len(sys.argv)>1 else measure()))
