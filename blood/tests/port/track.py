#!/usr/bin/env python3
"""Emit a joined tracker to stdout. Never convert a smoke result into row parity."""
import argparse
import csv
import re
import subprocess
import sys

from run import BASE, PIN, PROBES, ROOT

EXTRA = {
    'pyproject.toml': 'operations',
    'rust/crates/cortex-cli/tests/json_contract.rs': 'rust-service',
    'rust/crates/cortex/tests/smoke.rs': 'rust-service',
    'tests/test_backfill_embeddings.py': 'storage',
    'tests/test_backfill_short_embeddings.py': 'storage',
    'tests/test_cli_proposals.py': 'cli-api',
    'tests/test_core_backup.py': 'storage',
    'tests/test_embeddings.py': 'retrieval',
    'tests/test_migrations.py': 'storage',
    'tests/test_procedure_outcome_bridge.py': 'cognition',
}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT.parent, text=True)


def branches():
    """Report local tips and ancestry without switching or modifying branches."""
    local = dict(line.split() for line in git(
        'for-each-ref','--format=%(refname:short) %(objectname)','refs/heads/blood/port-*'
    ).splitlines())
    for group in sorted(PROBES):
        branch = 'blood/port-'+group
        tip = local.get(branch)
        if not tip:
            state = 'unavailable'
        elif tip == BASE:
            state = 'baseline'
        elif git('merge-base', BASE, tip).strip() != BASE:
            state = 'check-base'
        elif git('merge-base', 'HEAD', tip).strip() == tip:
            state = 'ancestor'
        else:
            state = 'review-required'
        print(branch,tip or '-',state,sep='\t')


def tracker():
    audit = ROOT/'docs/parity/file_audit.tsv'
    rows = list(csv.reader(audit.read_text().splitlines(), delimiter='\t', quoting=csv.QUOTE_NONE))
    owners = {r[0]: r[1] for r in rows}
    assert len(rows) == len(owners) == 427 and set(owners.values()) == PROBES.keys()
    changed = git('diff','--no-renames','--name-only',PIN,BASE,'--','.',':!blood').splitlines()
    assert len(changed) == 15 and set(changed)-owners.keys() == EXTRA.keys()
    out = csv.writer(sys.stdout, delimiter='\t', lineterminator='\n')
    out.writerow(['range','path','branch','subsystem_probe','source_symbols','native','tests','gap'])
    for path, group, count, native, tests, gap in rows:
        out.writerow(['pin',path,'blood/port-'+group,PROBES[group],count,native,tests,gap])
    for path in changed:
        group = owners.get(path) or EXTRA[path]
        out.writerow(['post-pin',path,'blood/port-'+group,PROBES[group],'','','','requires separate delta review'])
    print('427 pinned + 15 deltas / 15 owners', file=sys.stderr)


def boundaries():
    # Source scan plus linked dependencies. Intentional optional ORT loading
    # is reviewed separately. Test/oracle Python is outside the runtime.
    forbidden = re.compile(r'\b(exec[lv][pe]*|popen|system|posix_spawnp?|fork|dlopen|'
                           r'Py_Initialize|PyRun_\w+)\s*\(|std\.(?:sys\.)?[Pp]rocess\b')
    for source in [*ROOT.glob('*.blood'), *ROOT.glob('*.c')]:
        if not source.is_file():
            continue
        lines = source.read_text().splitlines()
        # The optional attention worker starts another copy of this executable.
        # Check the platform paths and fixed argv before allowing that one call.
        if source.name == 'attention_io.c':
            worker = [line.strip() for line in lines if re.search(r'\b(exe|argv)\b', line)]
            assert worker == [
                'char exe[PATH_MAX];',
                'uint32_t size = sizeof exe;',
                'if (_NSGetExecutablePath(exe, &size)) return 0;',
                'strcpy(exe, "/proc/self/exe");',
                'char *argv[] = {exe, "--attention-worker", (char *)db, NULL};',
                'posix_spawn(&pid, exe, &actions, NULL, argv, environ)) goto cleanup;',
            ], 'Review attention worker invocation'
        for i,line in enumerate(lines,1):
            if source.name == 'attention_io.c' and line.strip() == worker[-1]:
                continue
            if source.name == 'ort.c' and line.strip() == 'library = dlopen(lib, RTLD_NOW | RTLD_LOCAL);':
                continue
            assert not forbidden.search(line), (source.name,i)
    launcher = [line for line in (ROOT/'cortex').read_text().splitlines()
                if line.strip() and not line.startswith('#')]
    assert len(launcher) == 1 and launcher[0] == 'exec "${0%/*}/cortex-bin" "$@"'
    tool = ['otool','-L'] if sys.platform == 'darwin' else ['readelf','-d']
    output = subprocess.check_output([*tool,'cortex-bin'],cwd=ROOT,text=True)
    assert not re.search(r'python|libstd-.*\.so|librust|libcortex',output,re.I), output
    print(output.strip())
    print('PASS runtime boundary scan')


if __name__ == '__main__':
    if not __debug__:
        sys.exit('assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--boundaries',action='store_true')
    parser.add_argument('--branches',action='store_true')
    args = parser.parse_args()
    if args.branches:
        branches()
    elif args.boundaries:
        boundaries()
    else:
        tracker()
