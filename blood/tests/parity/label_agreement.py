"""Synthetic two-rater agreement including missing, duplicate and empty labels."""
from lifecycle import fixture, module, json, subprocess
from reader import ROOT

with fixture() as (_, db, __):
    oracle = module('label_independence')
    def run(sides, invalid=False):
        p = subprocess.run([ROOT/'cortex-bin', '--label-agreement'], capture_output=True,
                           input=json.dumps(sides), text=True, timeout=8, env=dict(PATH='', HOME=str(db.parent)))
        assert not p.stderr and p.returncode == (2 if invalid else 0)
        if invalid:
            assert not p.stdout
            return
        assert 'private' not in p.stdout
        return json.loads(p.stdout)
    left = ['private-a', [['private-1',['a','a']], ['private-2',[]], ['private-3',['b']], ['private-4',['b']]]]
    right = ['private-b', [['private-1',['a','b']], ['private-2',[]], ['private-3',['c']], ['private-5',[]]]]
    for sides in ([left], [left,right], [left, ['private-b', [['private-6', []]]]]):
        sets = [oracle.LabelSet(name,{k:set(v) for k,v in cases}) for name,cases in sides]
        got = run(sides)
        coverage = oracle.coverage(sets)
        scores = oracle.agreement(sets[0], sets[1] if len(sets)>1 else oracle.LabelSet())
        for key in ('cases','independent','single','independent_share'):
            assert got[key] == coverage[key]
        for key in ('mean_jaccard','exact','exact_share','zero_overlap'):
            assert got[key] == scores.get(key, 0 if key=='zero_overlap' else None)
    for sides in ([],[left,left],[['a',left[1]*2]],[['unattributed',left[1]]],[['a',[['bad',[None]]]]]):
        run(sides, True)
    print('Label overlap, uncovered cases, single-rater null and attribution checks passed')
