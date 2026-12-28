"""Focused privacy regressions. Run under the shared build lock from blood/."""
from pathlib import Path
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parents[2]
    binary = root/'cortex-bin'
    if any(p.stat().st_mtime_ns > binary.stat().st_mtime_ns for p in root.glob('*.blood')):
        raise SystemExit('Rebuild cortex-bin before running privacy checks')
    cases = ('privacy', 'viewer', 'consent', 'policy', 'erase', 'erasure_oracle', 'audit',
             'lifecycle', 'warm_counts', 'audience', 'surfaces', 'refusal', 'write_db',
             'readiness', 'upgrade')
    failed = []
    for case in cases:
        print(case, flush=True)
        if subprocess.call([sys.executable, '-B', f'tests/parity/{case}.py'], cwd=root):
            failed.append(case)
    if failed:
        raise SystemExit(f'Failed checks {failed}')
    print(f'PASS {len(cases)} focused privacy checks')


if __name__ == '__main__':
    main()
