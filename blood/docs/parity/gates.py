"""Bind reviewed dispositions to actual run-local output. Not a release approval."""
import argparse
from collections import Counter
import hashlib
import math
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = '281adaa04d61e2a35e0e2858bca9acc8811d8736'
START = '<!-- reviewed gates -->'
END = '<!-- end gates -->'


def measurement_proof(folder, source, subsystem_ids):
    """Keep repeat, indexed and subsystem evidence tied to the tested binary.

    Regressions are reportable outcomes, not reasons to discard measurements.
    """
    hashes = {}

    def read(name):
        raw = (folder/name).read_bytes()
        hashes[name] = hashlib.sha256(raw).hexdigest()
        return json.loads(raw)

    def timing(value):
        return type(value) in (float, int) and math.isfinite(value) and value >= 0

    first = read('matched.json')
    repeat = read(f'matched-{source[:7]}-repeat.json')
    graph = read('indexed_graph.json')
    pairs = read('subsystem_pairs.json')
    ablation = read('model_ablation.json')
    digest = first['rank']['binary_sha256']
    if not digest == repeat['rank']['binary_sha256'] == graph['sha256'] == pairs['binary_sha256']:
        raise ValueError('mixed release evidence')
    if ablation['binary_sha256'] != digest or ablation['index'] != 7:
        raise ValueError('stale index-7 ablation')
    if first['rank']['workload_sha256'] != repeat['rank']['workload_sha256']:
        raise ValueError('different snapshot workloads')
    expected = dict(absent=32, archive=32, broad=128, duplicate=32, immediate=128,
                    restart=128, revoked=32, startup=4, write=128)
    for report in (first, repeat):
        rank, mcp = report['rank'], report['mcp']
        if (rank['documents'], rank['queries'], mcp['documents']) != (1024, 320, 64):
            raise ValueError('unexpected corpus or query count')
        # Latencies without paired answers are not a matched experiment.
        # Keep genuine differences observable; reject incomplete evidence.
        def count(n, size):
            return type(n) is int and 0 <= n <= size

        def twice(values, size):
            return isinstance(values, list) and len(values) == 2 and all(count(n, size) for n in values)

        groups = {'absent', 'broad', 'immediate', 'restart', 'revoked'}
        if set(mcp.get('correctness', {})) != groups:
            raise ValueError('missing MCP answer comparison')
        for group, row in mcp['correctness'].items():
            size = expected[group] // 2
            if (row.get('n_per_run') != size or not twice(row.get('ordered_differences'), size)
                    or not twice(row.get('membership_differences'), size)
                    or any(m > o for m, o in zip(row['membership_differences'], row['ordered_differences']))):
                raise ValueError('incomplete MCP differences: ' + group)
            for arm in ('python', 'blood'):
                details = row.get(arm, {})
                errors = details.get('label_errors')
                if (not count(details.get('repeat_order_changes'), size)
                        or (errors is not None if group == 'broad' else not twice(errors, size))):
                    raise ValueError('invalid MCP labels: ' + group)
        for group in ('absent', 'broad', 'exact'):
            row = rank.get(group, {})
            if row.get('cases') != 80 or not all(count(row.get(k), 80) for k in
                    ('ordered_differences', 'first_differences', 'extra_answers', 'missed_answers')):
                raise ValueError('incomplete snapshot comparison: ' + group)
        if set(mcp['latency']) != set(expected):
            raise ValueError('missing latency group')
        for arm in ('python', 'blood'):
            for key, n in expected.items():
                row = mcp['latency'][key][arm]
                if row['n'] != n or not timing(row['p95_ms']):
                    raise ValueError(f'incomplete p95 evidence for {arm}/{key}')
            if not timing(rank[arm]['p95_ms']):
                raise ValueError('invalid snapshot latency')
    if (graph['mode'] != 'indexed' or len(graph['labels']) != 8 or
            [row['arm'] for row in graph['runs']] != ['python','blood','blood','python'] or
            any(len(row['answers']) != 8 or len(row['ms']) != 8 or not all(map(timing,row['ms']))
                for row in graph['runs'])):
        raise ValueError('incomplete indexed graph evidence')
    import statistics
    runs = graph['runs']
    if (graph['labels'][7] is not None or
            ablation['answers']['python_graph1_weight0.25'][0]['index'] != runs[0]['answers'][7]):
        raise ValueError('index-7 oracle or abstention label changed')
    for a, b in ((0, 3), (1, 2)):
        x, y = runs[a], runs[b]
        if (x['answers'] != y['answers'] or any(not r.get('bge') for r in (x, y))
                or (a == 0 and not (x.get('graph') and y.get('graph')))):
            raise ValueError('missing indexed participation or unstable answers')
        summary = graph['summary'][x['arm']]
        if (summary['median_ms'] != statistics.median(x['ms'] + y['ms'])
                or summary['correct'] != sum(i == j for i, j in zip(graph['labels'], x['answers']))):
            raise ValueError('indexed summary disagrees with runs')
    if graph['differing_indices'] != [i for i, pair in enumerate(zip(runs[0]['answers'], runs[1]['answers']))
                                      if pair[0] != pair[1]]:
        raise ValueError('incorrect indexed differences')
    if set(pairs['cases']) != set(subsystem_ids) or any(
            len(case['abba_ms']) != 4 or not all(map(timing,case['abba_ms'])) for case in pairs['cases'].values()):
        raise ValueError('incomplete subsystem comparisons')
    return digest, hashes


def file_proof(raw, subsystems, scripts):
    """A mapped row must name a real fixture, never an adjacent unrun test."""
    pending = {f['path']: sub['id'] for sub in subsystems for f in sub['files']}
    unmapped = Counter()
    limited = Counter()
    notes = set()
    for line in raw.decode().splitlines():
        path, group, _, native, checks, limitation = line.split('\t')
        if pending.pop(path, None) != group or not limitation.strip():
            raise ValueError('invalid or repeated file evidence: '+path)
        if limitation == 'unverified':
            if native or checks:
                raise ValueError('ambiguous unmapped row: '+path)
            unmapped[group] += 1
        elif not native or not checks or not set(checks.split(',')).issubset(scripts):
            raise ValueError('missing differential evidence: '+path)
        elif limitation != 'verified':
            # Column six describes remaining unverified behavior. It does not
            # stop being a limitation when the test in column five passes.
            limited[group] += 1
            notes.add(limitation)
    if pending:
        raise ValueError('file evidence incomplete')
    return dict(sha256=hashlib.sha256(raw).hexdigest(), unmapped=sum(unmapped.values()),
                unmapped_by_subsystem=dict(sorted(unmapped.items())),
                limited=sum(limited.values()), distinct_limitations=len(notes),
                limited_by_subsystem=dict(sorted(limited.items())))


def strict_gaps(report):
    files = report['file_evidence']
    return bool(report['counts'].get('blocked') or files['unmapped'] or files['limited'])


def suite_scripts():
    return [str(p.relative_to(ROOT)) for pattern in ('test_*.py','verify.py','tokenizer_diff.py',
                                                     'integration.py','tests/parity/*.py') for p in ROOT.glob(pattern)]


def evidence_tree(root, source, required):
    """Bind files used in the run, not just their paths or a binary checksum.

    Source-controlled checks can be changed after a run without changing the
    release binary. Require every reported script, mapped implementation,
    fixture and benchmark driver to match the recorded Git snapshot.
    """
    import subprocess
    if len(source) != 40 or any(c not in '0123456789abcdef' for c in source):
        raise ValueError('invalid tested source')
    raw = subprocess.check_output(['git', '-C', root, 'ls-tree', '-rz', source])
    files = set()
    drivers = {'docs/parity/' + name for name in (
        'matched.py', 'model_graph.py', 'model_ablation.py', 'subsystem_pairs.py', 'cli_evidence.py',
        'file_audit.tsv', 'gates.tsv')}
    for record in raw.split(b'\0'):
        if not record:
            continue
        meta, path = record.split(b'\t', 1)
        name = path.decode('utf-8')
        if name.startswith('docs/') and name not in drivers:
            continue
        if meta.split()[0] not in (b'100644', b'100755'):
            raise ValueError('unsupported evidence entry: ' + name)
        files.add(name)
    if not (required | drivers) <= files:
        raise ValueError('untracked evidence path')
    digest = hashlib.sha256()
    for name in sorted(files):
        file = root / name
        if file.is_symlink() or not file.is_file():
            raise ValueError('non-regular evidence path: ' + name)
        digest.update(name.encode() + b'\0' + hashlib.sha256(file.read_bytes()).digest())
    status = subprocess.run(['git', '-C', root, 'diff', '--quiet', '--no-ext-diff', '--no-textconv',
                             source, '--', *sorted(files)])
    if status.returncode:
        raise ValueError('working files differ from tested source')
    return dict(sha256=digest.hexdigest(), files=len(files))


def cli_flag_proof(matrix):
    """Recompute coverage from paired successes, not the report's missing list."""
    import re
    syntax = (ROOT/'cli_options.blood').read_text()
    flags = {name: set(json.loads(values)) for name, values in re.findall(
        r'if op=="([a-z-]+)" \{ return (\[.*?\]) \}', syntax)}
    flags['dashboard'].discard('--allow-review')  # Blood-only launch gate
    if sum(map(len, flags.values())) != 79 or not flags.keys() <= matrix.keys():
        raise ValueError('review command/option inventory')
    for name, required in flags.items():
        seen = {flag for pair in matrix[name]['paired'] if pair['exit'] == 0 for flag in pair['flags']}
        if not required <= seen:
            raise ValueError('missing paired flag evidence: ' + name)


def dispositions(subsystems):
    rows = {}
    for line in (HERE/'gates.tsv').read_text().splitlines():
        key, status, names, detail = line.split('\t')
        if key in rows or status not in ('pass','blocked') or not names or not detail:
            raise ValueError(line)
        scripts = [f'{n}.py' if n.startswith('test_') else f'tests/parity/{n}.py' for n in names.split()]
        rows[key] = dict(status=status, scripts=scripts, evidence=detail)
    expected = [t['id'] for s in subsystems for t in s['parity']['tests']]
    if len(expected) != 51 or len(rows) != 51 or set(rows) != set(expected):
        raise ValueError('gate inventory drift')
    return rows


def reviewed(subsystems):
    rows = dispositions(subsystems)
    digest, hashes = measurement_proof(HERE, SOURCE, [item['id'] for item in subsystems])
    paths = {path for line in (HERE/'file_audit.tsv').read_text().splitlines()
             for path in line.split('\t')[3].split(',') if path}
    tree = evidence_tree(ROOT, SOURCE, paths | set(suite_scripts()))
    return dict(tested_source=SOURCE, tested_tree=tree, release_sha256=digest, benchmark='matched.json',
                file_evidence=file_proof((HERE/'file_audit.tsv').read_bytes(), subsystems, set(suite_scripts())),
                measurement_sha256=hashes, counts=dict(Counter(r['status'] for r in rows.values())), gates=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('suite',nargs='?',type=Path,help='stdout from bash tests/parity/run-local.sh')
    parser.add_argument('--write',action='store_true',help='update the reviewed table')
    parser.add_argument('--strict',action='store_true',help='fail on blocked contracts, unmapped paths or remaining file limitations')
    parser.add_argument('--gaps', action='store_true',
                        help='inspect current file and contract gaps without certifying a release')
    args = parser.parse_args()
    if args.gaps:
        if args.suite or args.write:
            parser.error('--gaps cannot review or write release evidence')
        import file_audit
        import os
        manifest, mapping = file_audit.load_manifest()
        base = Path(os.environ.get('CORTEX_SRC', file_audit.DEFAULT_SOURCE))
        rows = file_audit.build_rows(base, manifest, mapping)
        if file_audit.check_existing(rows, file_audit.render(rows)):
            return 1
        contracts = dispositions(manifest['subsystems'])
        scripts = set(suite_scripts())
        for key, row in contracts.items():
            if not set(row['scripts']) <= scripts:
                raise SystemExit('missing fixture for ' + key)
        files = file_proof(file_audit.TSV_PATH.read_bytes(), manifest['subsystems'], scripts)
        blocked = sorted(key for key, row in contracts.items() if row['status'] == 'blocked')
        print('Static review only. No current release certification.')
        print('Blocked contracts:', ', '.join(blocked) or 'none')
        print(f"{files['unmapped']} unmapped files, {files['limited']} with limitations "
              f"({files['distinct_limitations']} distinct notes)")
        gaps = strict_gaps(dict(counts={'blocked': len(blocked)}, file_evidence=files))
        return int(args.strict and gaps)
    if not args.suite:
        parser.error('provide suite output or use --gaps')
    manifest = json.loads((HERE/'manifest.json').read_text())
    report = reviewed(manifest['subsystems'])
    if report != manifest['verification']:
        raise SystemExit('regenerate manifest')
    lines = args.suite.read_text().splitlines()
    digest = hashlib.sha256((ROOT/'cortex-bin').read_bytes()).hexdigest()
    if (digest != report['release_sha256'] or lines.count(digest+'  cortex-bin') != 1
            or not any('executed=62 passed=62 failed=0 skipped=0 refused=0' in x for x in lines)
            or not any(x.startswith('PASS: 427 production files across 15 subsystems at d084c8c95; 51 parity tests') for x in lines)):
        raise SystemExit('release, unit or inventory mismatch; re-review before updating')
    if report['gates']['P-CLI-01']['status']=='pass' or 'tests/parity/dashboard_cli.py' in report['gates']['P-CLI-01']['scripts']:
        blob=(HERE/'cli_evidence.json').read_bytes()
        evidence=json.loads(blob)
        matrix=evidence['commands']
        cli_flag_proof(matrix)
        names=json.loads((ROOT/'tests/parity/fixtures/cli_commands.json').read_text())['integrated_subsets']
        if (lines.count(hashlib.sha256(blob).hexdigest()+'  cli_evidence.json')!=1
                or evidence['binary_sha256']!=digest or set(names)!=set(matrix) or len(matrix)!=58
                or any(row['unobserved_flags'] or not any(item['exit']==0 for item in row['paired']) for row in matrix.values())):
            raise SystemExit('missing or stale paired CLI evidence')
        for row in matrix.values():
            for item in row['paired']:
                if 'tests/parity/'+item['fixture']+'.py' not in report['gates']['P-CLI-01']['scripts']:
                    raise SystemExit('unbound CLI evidence fixture')
    scripts = suite_scripts()
    if (Counter(x[5:] for x in lines if x.startswith('pass ')) != Counter(scripts)
            or any(x.startswith('FAIL') for x in lines) or lines[-1] != f'{len(scripts)} scripts passed, 0 failed'):
        raise SystemExit('incomplete or failed supporting suite')
    table = [START, '', f"**{report['counts'].get('pass',0)} fixture passes, {report['counts'].get('blocked',0)} blocked** at `{SOURCE[:7]}`. "
             f"{len(scripts)} supporting scripts, including negative controls. No subsystem sign-off.", '',
             'Gate | Result | Scripts (.py) | Evidence or blocking requirement', '---|---|---|---']
    for key, row in report['gates'].items():
        if not set(row['scripts']).issubset(scripts):
            raise SystemExit('missing evidence: '+key)
        names = ', '.join(Path(x).stem for x in row['scripts'])
        table.append(f"{key} | {row['status']} | {names} | {row['evidence']}")
        print(key, row['status'], names)
    text = '\n'.join([*table,'',END])
    path = HERE/'PARITY.md'
    original = path.read_text()
    before, rest = original.split(START)
    _, after = rest.split(END)
    updated = before + text + after
    if args.write:
        path.write_text(updated)
    elif original != updated:
        raise SystemExit('PARITY.md stale')
    print(table[2])
    missing = report['file_evidence']['unmapped']
    files = report['file_evidence']
    print(f"{missing} unmapped files; {files['limited']} mapped with remaining limitations "
          f"({files['distinct_limitations']} distinct notes).")
    if args.strict and strict_gaps(report):
        raise SystemExit(1)


if __name__ == '__main__':
    raise SystemExit(main())
