"""Focused source release gate. The shipped package has no Python dependency."""
import csv
import fcntl
import os
from pathlib import Path
import subprocess
import sys
import tempfile

BLOOD = Path(__file__).resolve().parents[2]
REPO = BLOOD.parent
PIN = 'd084c8c95cda32f751a461fd72f43150e3ccfbcd'
ORACLE = Path(os.environ['CORTEX_SRC']).resolve()
BASE = 'eb94fb54efe14f58889847fbed42506450b9c485'


def checked(*args, cwd=BLOOD):
    print('checking', args[-1], flush=True)
    with open('/tmp/cortex-blood-port-build.lock', 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        subprocess.run(args, check=True, env=env, cwd=cwd)


with tempfile.TemporaryDirectory() as scratch:
    home = str(Path(scratch).resolve())
    env = dict(HOME=home, HERMES_HOME=home, TMPDIR=home, PATH=os.environ['PATH'],
               CORTEX_SRC=str(ORACLE), CORTEX_LIVE_DISCOVERY='0', CORTEX_PRELOAD='0',
               GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_ALLOW_PROTOCOL='',
               GIT_NO_LAZY_FETCH='1', PYTHONDONTWRITEBYTECODE='1')
    head = subprocess.check_output(['git', '-C', ORACLE, 'rev-parse', 'HEAD'], env=env, text=True).strip()
    if head != PIN:
        sys.exit('wrong oracle revision')
    with (BLOOD / 'docs/parity/file_audit.tsv').open() as source:
        paths = [row[0] for row in csv.reader(source, delimiter='\t') if row[1] == 'operations']
    if len(paths) != 22:
        sys.exit('review changed operations inventory')
    for name in paths:
        expected = subprocess.check_output(['git', 'show', BASE + ':' + name], cwd=REPO, env=env)
        if expected != (ORACLE / name).read_bytes() or expected != (REPO / name).read_bytes():
            sys.exit('review changed operations input: ' + name)
    print('22 operations files agree across the oracle, base and working tree')
    checked(sys.executable, '-B', 'scripts/check_repository.py', cwd=REPO)
    checked('blood', 'build', '--release', '-o', 'cortex-bin')
    checked('blood', 'build', '--release', '-o', '../../.native-lib/cortex-ops',
            cwd=BLOOD / 'packaging/operations')
    for test in ['operations/runtime_package', 'operations/source_trial', 'parity/isolated_package', 'parity/unit_audit',
                 'parity/adapter_preflight', 'parity/source_audit', 'parity/plugin_drift',
                 'parity/release_checks']:
        checked(sys.executable, '-B', 'tests/' + test + '.py')
    print('PASS focused operations release gate')
