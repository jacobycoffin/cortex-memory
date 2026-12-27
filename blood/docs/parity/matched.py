"""Linux, offline. Persistent MCP lifecycle plus snapshot ranking (aggregate only)."""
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

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / 'tests/parity'))
from scale import corpus, measure, ROOT
from paired import peak
from schema import isolate


def run(arm, home, docs):
    db = home / 'cortex.db'
    isolate(str(home))(db).close()
    db.chmod(0o600)
    env = dict(HOME=str(home), HERMES_HOME=str(home), CORTEX_HOME=str(home),
               CORTEX_DB=str(db), CORTEX_BLOOD_DB=str(db), CORTEX_BLOOD_WRITES='yes',
               CORTEX_SRC=os.environ['CORTEX_SRC'], PATH='', TMPDIR=str(home),
               CORTEX_LIVE_DISCOVERY='0', CORTEX_PRELOAD='0', CORTEX_SEMANTIC_WEIGHT='0',
               CORTEX_MODEL_DIR=str(home/'missing'), CORTEX_MCP_QUIET='1', PYTHONHASHSEED='0')
    cmd = ([ROOT/'cortex-bin', '--mcp'] if arm == 'blood' else
           [sys.executable, '-B', Path(__file__).resolve(), '--oracle'])
    samples, answers, ids, peaks = {}, {}, [], []
    seq = 0

    def call(group, tool=None, **args):
        nonlocal seq
        seq += 1
        params = dict(name=tool, arguments=args) if tool else {}
        packet = dict(jsonrpc='2.0', id=seq, method='tools/call' if tool else 'initialize', params=params)
        wire = json.dumps(packet)+'\n'
        start = time.perf_counter_ns() if tool else launched
        proc.stdin.write(wire)
        proc.stdin.flush()
        if not select.select([proc.stdout], [], [], 20)[0]:
            raise TimeoutError(group)
        line = proc.stdout.readline()
        samples.setdefault(group, []).append((time.perf_counter_ns()-start)/1e6)
        response = json.loads(line)
        assert response['id'] == seq and 'result' in response, (arm, group, seq)
        if tool:
            result = response['result']
            assert not result['isError'], (arm, group, seq)
            return json.loads(result['content'][0]['text'])

    def lookup(group, query, expected=None):
        rows = call(group, 'memory_search', query=query)['results']
        order = [docs.index(row['content']) for row in rows]
        answers.setdefault(group, []).append((order, expected))

    for restart in (False, True):
        launched = time.perf_counter_ns()
        with subprocess.Popen(cmd, stdin=-1, stdout=-1, text=True, env=env, cwd=home) as proc:
            try:
                call('startup')
                if not restart:
                    for i, text in enumerate(docs):
                        row = call('write', 'remember', content=text)
                        assert row['created'] and row['id'] not in ids
                        ids.append(row['id'])
                        if not i % 4:
                            repeat = call('duplicate', 'remember', content=text)
                            assert not repeat['created'] and repeat['id'] == ids[i]
                        lookup('immediate', f'box{i:05d}', i)
                    for i, text in enumerate(docs):
                        lookup('broad', ' '.join(text.split()[1:3]))
                        if not i % 4:
                            lookup('absent', f'quartz zebra void{i}', -1)
                            assert call('archive', 'forget', id=ids[i][:8])['id'] == ids[i]
                            lookup('revoked', f'box{i:05d}', -1)
                else:
                    for i in range(len(docs)):
                        lookup('restart', f'box{i:05d}', i if i % 4 else -1)
                peaks.append(peak(proc.pid))
                proc.stdin.close()
                assert proc.wait(timeout=10) == 0
            finally:
                if proc.poll() is None:
                    proc.kill()
        with sqlite3.connect(db.as_uri()+'?mode=ro', uri=True) as c:
            assert c.execute('pragma integrity_check').fetchone() == ('ok',)
            assert sorted(c.execute('select content,state from memories')) == sorted(
                (text, 'active' if i % 4 else 'archived') for i, text in enumerate(docs))
        c.close()
    return samples, answers, max(peaks)


def compare():
    docs, _ = corpus(64, 4)
    runs = {'python': [], 'blood': []}
    for arm in ('python', 'blood', 'blood', 'python'):
        with tempfile.TemporaryDirectory() as tmp:
            runs[arm].append(run(arm, Path(tmp), docs))
    result = dict(documents=len(docs), peak_kib={}, latency={}, correctness={})
    for arm, pair in runs.items():
        result['peak_kib'][arm] = [r[2] for r in pair]
        for group in pair[0][0]:
            times = sorted(pair[0][0][group]+pair[1][0][group])
            result['latency'].setdefault(group, {})[arm] = dict(
                n=len(times), median_ms=statistics.median(times), p95_ms=times[(95*len(times)-1)//100])
        for group, rows in pair[0][1].items():
            other = pair[1][1][group]
            assert len(rows) == len(other)
            failures = [sum((bool(order) if label == -1 else order[:1] != [label])
                            for order, label in r[1][group] if label is not None) for r in pair]
            result['correctness'].setdefault(group, dict(n_per_run=len(rows)))[arm] = dict(
                label_errors=failures if group != 'broad' else None,
                repeat_order_changes=sum(a != b for a, b in zip(rows, other, strict=True)))
    for group, data in result['correctness'].items():
        data['ordered_differences'] = [sum(a != b for a, b in zip(x[1][group], y[1][group], strict=True))
                                       for x, y in zip(runs['python'], runs['blood'])]
        data['membership_differences'] = [
            sum(sorted(a[0]) != sorted(b[0]) for a, b in zip(x[1][group], y[1][group], strict=True))
            for x, y in zip(runs['python'], runs['blood'], strict=True)]
    for row in result['latency'].values():
        assert row['python']['n'] == row['blood']['n']
        row['slower_blood'] = [k for k in ('median_ms','p95_ms') if row['blood'][k] > row['python'][k]]
    return result


if __name__ == '__main__':
    if sys.argv[1:] == ['--oracle']:
        from python_arm import _cortex_modules
        _cortex_modules()
        from _cortex_bench_src.mcp_server import serve
        raise SystemExit(serve())
    with tempfile.TemporaryDirectory() as tmp:
        isolate(tmp)
        digest = hashlib.sha256((ROOT/'cortex-bin').read_bytes()).hexdigest()
        import contextlib
        with contextlib.redirect_stdout(sys.stderr):
            report = dict(mcp=compare(), rank=measure(1024, 320))
        assert report['rank']['binary_sha256'] == digest
        print(json.dumps(report, indent=2, sort_keys=True))
