"""Fictional catalog stress test. Report only aggregate counts, never record text or IDs."""
import argparse
import hashlib
import json
import random
import statistics
import tempfile
from pathlib import Path
from paired import max_peak
from rank_bench import ROOT, trial, add, isolate


def corpus(size, count):
    rand = random.Random(5162026)
    colors = 'amber cobalt violet crimson granite scarlet silver jade azure golden'.split()
    items = 'sail compass lantern bicycle paddle telescope notebook umbrella cabin kettle'.split()
    places = 'river garden mountain harbor palace castle orchard glacier forest station'.split()
    records, workload = [], []
    for i in range(size):
        color, item, place = [rand.choice(group) for group in (colors, items, places)]
        label = f'box{i:05d}'
        records.append(f'The {color} {item} from the {place} belongs to {label} in aisle {i%43}.')
        workload.append([(f'{label} {item}',i),(f'{place} {color} {item}',None),
                         (f'where is {label} from the {place}?',i),
                         (f'unknown{label} zebra quartz',-1)])
    return records,[rand.choice(workload)[i%4] for i in range(count)]


def measure(size,count):
    records,cases = corpus(size,count)
    questions = [q for q,_ in cases]
    sha = lambda b: hashlib.sha256(b).hexdigest()
    binary = sha((ROOT/'cortex-bin').read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        store = isolate(tmp)(Path(tmp)/'source.db')
        try:
            ids = [add(store,d) for d in records]
            print('synthetic corpus ready:',len(ids),flush=True)
            runs = []
            for name in ('python','blood','blood','python'):
                with tempfile.TemporaryDirectory(dir=tmp) as d:
                    runs.append(trial(name,Path(d),ids,store._conn,questions))
                print(name,'finished',len(runs[-1]['results']),flush=True)
        finally:
            store.close()
    assert sha((ROOT/'cortex-bin').read_bytes()) == binary
    report = dict(documents=size,queries=count,binary_sha256=binary,
                  workload_sha256=sha(json.dumps([records,cases]).encode()))
    for name in ('python','blood'):
        a,b = [r for r in runs if r['name']==name]
        times = sorted(a['ms']+b['ms'])
        hit = [row[:1]==[target] for row,(_,target) in zip(a['results'],cases)
               if target is not None and target>=0]
        absent = [not row for row,(_,target) in zip(a['results'],cases) if target==-1]
        report[name] = dict(median_ms=statistics.median(times),p95_ms=times[(95*len(times)-1)//100],
                            peak_kib=max_peak([a['peak_kib'],b['peak_kib']]),
                            repeated_differences=sum(x!=y for x,y in zip(a['results'],b['results'])),
                            target_hits=sum(hit),target_cases=len(hit),abstained=sum(absent),absent_cases=len(absent))
    for index,kind in enumerate(['exact','broad','question','absent']):
        pairs=list(zip(runs[0]['results'][index::4],runs[1]['results'][index::4]))
        report[kind]=dict(cases=len(pairs),ordered_differences=sum(x!=y for x,y in pairs),
                          first_differences=sum(x[:1]!=y[:1] for x,y in pairs),
                          extra_answers=sum(not x and bool(y) for x,y in pairs),
                          missed_answers=sum(bool(x) and not y for x,y in pairs))
    return report


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--size',type=int,default=512)
    parser.add_argument('--count',type=int,default=160)
    args=parser.parse_args()
    assert 4<=args.size<=10000 and 4<=args.count<=10000
    print(json.dumps(measure(args.size,args.count),sort_keys=True))
