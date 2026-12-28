"""Validate a local aggregate CI report against the current release binary."""
import copy
import hashlib
import json
import math
import sys
from evaluation_ci import PIN, ROOT, TESTS


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def validate(report, digest):
    require(report['oracle']==PIN and report['binary_sha256']==digest, 'build mismatch')
    require(report['tests']==dict.fromkeys(TESTS, 'passed'), 'incomplete checks')
    require(report['live_clients'] is None and report['live_outcomes'] is None, 'unsupported live claim')
    rank = report['evaluation_evidence']
    require(rank['binary_sha256']==digest and rank['oracle']==PIN, 'mixed measurements')
    require(rank['fixture_sha256']==hashlib.sha256((ROOT/'fixture.json').read_bytes()).hexdigest(),
            'changed workload')
    require((rank['documents'], rank['queries'], rank['positive_labels'])==(48,30,24), 'wrong corpus')
    require(rank['ordered_differences']==0 and rank['system'] in ('Darwin','Linux'), 'rank trace mismatch')
    require(rank['recall_at_10']==rank['mrr']==0.875 and rank['context_tokens_p50']==19,
            'unexpected rank or context result')
    for arm in ('blood','python'):
        row = rank['summary'][arm]
        require((row['cold_runs'],row['memory_runs'],row['n'])==(4,4,120), 'missing trials')
        for field in ('first_ms','median_ms','p95_ms','p99_ms','maximum_ms','peak_kib'):
            x = row[field]
            require(type(x) in (float,int) and math.isfinite(x) and x>0, 'invalid measurement')
        require(row['median_ms']<=row['p95_ms']<=row['p99_ms']<=row['maximum_ms'], 'invalid tail')
    replay = report['frozen_replay']
    require(replay['used_cases']==8, 'missing used-event replay')
    require((replay['references'],replay['retired'],replay['fixed']['cases'])==(2,2,25), 'wrong cohort')
    require(set(replay['ablations'])=={'fixed','no_graph','no_expansion','adaptive'}, 'missing policy')
    for row in [replay['fixed'],*replay['ablations'].values()]:
        require(row['cases']==(25 if row is replay['fixed'] else 24), 'unmatched cohorts')
        for field in ('hit_at_k','mean_precision_at_k','mean_recall_at_k','zero_result_rate','mrr'):
            x = row[field]
            require(type(x) in (float,int) and 0<=x<=1, 'missing quality evidence')
    rows = report['usefulness']
    require(len(rows)==4 and {(r['client'],r['policy']) for r in rows}==
            {(c,p) for c in ('cli','mcp') for p in ('candidate','fixed')}, 'missing client pair')
    for row in rows:
        require((row['sessions'], row['turns'], row['correction_probes'])==(3,9,2), 'incomplete sessions')
        require(row['outcome_observations']==0 and row['success_rate'] is None, 'inferred outcomes')
        require(row['manual_reviews']==row['repeated_instructions']==row['correction_uptake']==1,
                'missing review, repetition or correction')
        require(row['irrelevant_turns']==(0 if row['policy']=='candidate' else 3), 'changed suppression')


def main():
    report = json.load(sys.stdin)
    digest = hashlib.sha256((ROOT/'cortex-bin').read_bytes()).hexdigest()
    validate(report, digest)
    for path in (('tests','usefulness'), ('evaluation_evidence','binary_sha256'),
                 ('evaluation_evidence','summary','blood','peak_kib'),
                 ('frozen_replay','ablations','adaptive'), ('usefulness',0,'success_rate')):
        changed = copy.deepcopy(report)
        target = changed
        for key in path[:-1]:
            target = target[key]
        del target[path[-1]]
        try:
            validate(changed, digest)
        except (ValueError, KeyError, TypeError):
            continue
        raise ValueError('accepted incomplete evidence')
    print('Complete synthetic evaluation evidence for this binary. Live evidence remains missing.')


if __name__=='__main__':
    main()
