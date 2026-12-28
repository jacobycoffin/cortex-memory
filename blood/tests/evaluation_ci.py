"""Offline CI entrypoint. Requires prepared native dependencies and pinned CORTEX_SRC."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PIN = 'd084c8c95cda32f751a461fd72f43150e3ccfbcd'
TESTS = ('label_agreement', 'frozen_replay', 'usefulness', 'evaluation_evidence',
         'frozen', 'slo_check', 'ab_coverage', 'ablation_counts', 'extraction_check')
LOCK = '/tmp/cortex-blood-port-build.lock'


def locked(command):
    with open(LOCK, 'a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return subprocess.run(command, cwd=ROOT, capture_output=True, timeout=600)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--built', action='store_true', help='check an existing release binary')
    args = parser.parse_args()
    if not __debug__ or os.environ.get('PYTHONOPTIMIZE'):
        raise SystemExit('Assertions required')
    source = Path(os.environ['CORTEX_SRC']).resolve()
    if subprocess.check_output(['git', '-C', source, 'rev-parse', 'HEAD'], text=True).strip()!=PIN:
        raise SystemExit('Wrong oracle revision')
    if subprocess.check_output(['git', '-C', source, 'status', '--porcelain']):
        raise SystemExit('Dirty oracle')
    binary = ROOT/'cortex-bin'
    if not args.built:
        for command in (['blood','check','--all-errors'], ['blood','build','--release','-o','cortex-bin']):
            result = locked(command)
            if result.returncode:
                sys.stderr.buffer.write(result.stderr)
                raise SystemExit(result.returncode)
    digest = lambda: hashlib.sha256(binary.read_bytes()).hexdigest()
    report = dict(oracle=PIN, binary_sha256=digest(), tests=dict.fromkeys(TESTS, 'missing'),
                  live_outcomes=None, live_clients=None)
    try:
        for name in TESTS:
            print('Testing', name, file=sys.stderr, flush=True)
            result = locked([sys.executable, '-B', f'tests/parity/{name}.py'])
            if result.returncode or not result.stdout.strip() or digest()!=report['binary_sha256']:
                report['tests'][name] = 'failed'
                raise SystemExit(f'{name} failed or incomplete, rerun separately for diagnostics')
            if name in ('evaluation_evidence','frozen_replay','usefulness'):
                report[name] = json.loads(result.stdout)
            report['tests'][name] = 'passed'
    finally:
        print(json.dumps(report, sort_keys=True, allow_nan=False))


if __name__ == '__main__':
    main()
