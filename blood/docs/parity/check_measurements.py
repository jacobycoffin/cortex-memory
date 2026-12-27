"""Regression checks for the recorded measurements; never edits tracked evidence."""
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from gates import HERE, SOURCE, measurement_proof, file_proof, suite_scripts


def main():
    manifest = json.loads((HERE/'manifest.json').read_text())
    ids = [item['id'] for item in manifest['subsystems']]
    expected = manifest['verification']
    audit = (HERE/'file_audit.tsv').read_bytes()
    scripts = set(suite_scripts())
    subsystems = manifest['subsystems']
    assert file_proof(audit, subsystems, scripts) == expected['file_evidence']
    from gates import ROOT, evidence_tree, strict_gaps
    # Even a fully green fixture table must not erase partial implementation rows.
    def check_gap(remaining):
        sample = [{'id':'storage','files':[{'path':'core_backup.py'}]}]
        row = b'core_backup.py\tstorage\t6\treader.blood\ttests/parity/storage_reports.py\t' + remaining
        proof = file_proof(row, sample, scripts)
        return strict_gaps({'counts':{'pass':51},'file_evidence':proof})
    assert check_gap(b'No restore or pinning') and not check_gap(b'verified')
    assert strict_gaps({'counts':{'pass':51},'file_evidence':expected['file_evidence']})
    print('Verified mapped limitations cannot pass strict even with 51 green fixtures')
    native = {name for row in audit.decode().splitlines() for name in row.split('\t')[3].split(',') if name}
    assert evidence_tree(ROOT, SOURCE, native | scripts) == expected['tested_tree']
    for revision, names in [(SOURCE, {'tests/parity/missing-evidence.py'}), ('not-a-revision', scripts)]:
        try:
            evidence_tree(ROOT, revision, names)
        except ValueError:
            pass
        else:
            raise AssertionError('accepted untracked script or invalid revision')
    # A rerun is required after a script changes even if cortex-bin is identical.
    import subprocess
    with TemporaryDirectory() as tmp:
        repo = Path(tmp)
        def git(*args):
            return subprocess.check_output(['git', '-C', repo, '-c', 'core.hooksPath=/dev/null',
                '-c', 'user.name=Test', '-c', 'user.email=fixture@invalid.example', *args], text=True).strip()
        git('init', '-q')
        folder = repo/'docs'/'parity'
        folder.mkdir(parents=True)
        for name in ('matched.py','model_graph.py','model_ablation.py','subsystem_pairs.py','cli_evidence.py','gates.tsv','file_audit.tsv'):
            (folder/name).touch()
        script=repo/'check.py'
        script.write_text('assert True\n')
        git('add', '.')
        git('commit', '-qm', 'fixture')
        source=git('rev-parse','HEAD')
        assert evidence_tree(repo,source,{'check.py'})['files']==8
        script.write_text('assert False\n')
        try:
            evidence_tree(repo,source,{'check.py'})
        except ValueError as exc:
            assert 'differ' in str(exc)
        else:
            raise AssertionError('accepted changed script without rerunning')
    print('Verified source tree and rejected missing, malformed and post-run evidence')
    first = audit.splitlines(keepends=True)[0]
    for raw, ran in ((audit[len(first):], scripts), (first+audit, scripts), (audit, set())):
        try:
            file_proof(raw, subsystems, ran)
        except ValueError:
            pass
        else:
            raise AssertionError('accepted incomplete or duplicate mapping evidence')
    print('Verified per-file evidence hash, missing row, duplicate and unrun fixture rejection')
    from gates import cli_flag_proof
    matrix = json.loads((HERE/'cli_evidence.json').read_text())['commands']
    cli_flag_proof(matrix)
    for pair in matrix['traces']['paired']:
        if '--limit' in pair['flags']:
            pair['exit'] = 1
    try:
        cli_flag_proof(matrix)
    except ValueError as exc:
        assert 'traces' in str(exc)
    else:
        raise AssertionError('trusted an empty unobserved_flags despite missing successful --limit')
    print('Verified flag inventory and rejected traces --limit with failures only')
    digest, files = measurement_proof(HERE, SOURCE, ids)
    assert digest == expected['release_sha256'] and files == expected['measurement_sha256']
    repeat = f'matched-{SOURCE[:7]}-repeat.json'
    mutations = [
        ('model_ablation.json', lambda data: data.update(binary_sha256='0'*64)),
        ('indexed_graph.json', lambda data: data['labels'].__setitem__(7, 1)),
        (repeat, lambda data: data['mcp'].pop('correctness')),
        (repeat, lambda data: data['mcp']['correctness']['restart']['blood'].update(label_errors=[0])),
        (repeat, lambda data: data['mcp']['correctness']['broad'].update(ordered_differences=[0,65])),
        ('matched.json', lambda data: data['rank']['exact'].pop('ordered_differences')),
        ('indexed_graph.json', lambda data: data['runs'][1].update(bge=0)),
        ('indexed_graph.json', lambda data: data['summary']['blood'].update(correct=99)),
        ('indexed_graph.json', lambda data: data.update(differing_indices=[99])),
        (repeat, lambda data: data['rank'].update(binary_sha256='0'*64)),
        (repeat, lambda data: data['rank'].update(workload_sha256='0'*64)),
        (repeat, lambda data: data['mcp']['latency']['absent']['blood'].update(n=1)),
        ('matched.json', lambda data: data['rank']['python'].update(p95_ms=float('nan'))),
        ('indexed_graph.json', lambda data: data['runs'][0]['answers'].pop()),
        ('subsystem_pairs.json', lambda data: data['cases'].pop(ids[0])),
    ]
    with TemporaryDirectory() as root:
        folder = Path(root)
        for name in files:
            shutil.copyfile(HERE/name, folder/name)
        for name, mutate in mutations:
            target = folder/name
            report = json.loads(target.read_bytes())
            mutate(report)
            target.write_text(json.dumps(report))
            try:
                measurement_proof(folder, SOURCE, ids)
            except ValueError:
                pass
            else:
                raise AssertionError(name)
            shutil.copyfile(HERE/name, target)
        # A slower tail is valid evidence but must invalidate the old manifest.
        data = json.loads((folder/repeat).read_bytes())
        data['mcp']['latency']['absent']['blood']['p95_ms'] += 100
        (folder/repeat).write_text(json.dumps(data))
        assert measurement_proof(folder, SOURCE, ids)[1] != files
    print(f'Verified {len(files)} measurement digests, {len(mutations)} rejection controls and changed-tail detection')


if __name__ == '__main__':
    main()
