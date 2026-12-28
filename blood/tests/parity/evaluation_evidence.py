"""Aggregate matched rank diagnostics only. No raw trials on stdout or disk."""
import hashlib
import json
import math
import os
import platform
import statistics
import subprocess
import sys
from rank_bench import ROOT, cases, docs, fixture, measure

if not __debug__ or sys.platform not in ('darwin', 'linux'):
    raise SystemExit('Requires assertions and Darwin or Linux')
if hashlib.sha256(fixture).hexdigest() != '0437463d211b645a0bd6d17eabd30e93b78aad07b27ffbb5f1a2f2c98acc7df7':
    raise SystemExit('Fixture changed')
report = measure()
runs = report.pop('runs')
assert [r['name'] for r in runs] == ['python','blood','blood','python']*2
for arm in ('blood', 'python'):
    group = [r for r in runs if r['name']==arm]
    for r in group:
        assert len(r['results'])==len(r['ms'])==len(cases)
        assert all(math.isfinite(t) and t>0 for t in [*r['ms'], r['first_ms']])
    times = sorted(t for r in group for t in r['ms'])
    summary = report['summary'][arm]
    summary.update(n=len(times), p99_ms=times[math.ceil(.99*len(times))-1], maximum_ms=max(times),
                   cold_runs=len(group), memory_runs=sum(bool(r['peak_kib']) for r in group))
    if summary['memory_runs'] != len(group):
        summary['peak_kib'] = None
rows = runs[0]['results']
ranks = [hits.index(q['expected'])+1 if q['expected'] in hits else 0
         for hits, q in zip(rows,cases,strict=True) if q['expected'] is not None]
context = [math.ceil(len('\n'.join(docs[i] for i in hits))/4) for hits in rows]
report.update(oracle=subprocess.check_output(['git','-C',os.environ['CORTEX_SRC'],'rev-parse','HEAD'],text=True).strip(),
              system=platform.system(), machine=platform.machine(), python=platform.python_version(),
              documents=len(docs), queries=len(rows), positive_labels=len(ranks),
              recall_at_10=statistics.mean(bool(r) for r in ranks),
              mrr=statistics.mean(1/r if r else 0 for r in ranks),
              context_tokens_p50=statistics.median(context),
              ordered_differences=0, mode='synthetic lexical graph0 k10')
print(json.dumps(report,sort_keys=True,allow_nan=False),flush=True)
if any(report['summary'][a]['peak_kib'] is None for a in ('blood','python')):
    raise SystemExit('Missing peak RSS evidence')
