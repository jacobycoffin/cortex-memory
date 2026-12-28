#!/usr/bin/env python3
"""Focused synthetic integration checks. Acquire the shared lock per command."""
import argparse
import shutil
import hashlib
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from locked import locked

ROOT = Path(__file__).resolve().parents[2]
PIN = 'd084c8c95cda32f751a461fd72f43150e3ccfbcd'
BASE = 'eb94fb54efe14f58889847fbed42506450b9c485'
PROBES = {
    'storage': 'crud',
    'cli-api': 'cli_remember',
    'admission': 'admission',
    'cognition': 'belief',
    'evaluation': 'eval_metrics',
    'lifecycle': 'lifecycle',
    'observability': 'audit',
    'operations': 'unit_audit',
    'provider-hermes': 'builtin_event',
    'relations-entities': 'entity',
    'retrieval': 'reader',
    'rust-service': 'headless',
    'security-privacy': 'refusal',
    'sync-federation': 'review_share',
    'viewer': 'viewer_metric',
}


def oracle():
    target = Path(os.environ['CORTEX_RUST_TARGET']).resolve(strict=True)
    exe = target/'debug/cortex-cli'
    assert (target/'source').read_text().strip() == PIN
    hashes = dict(line.split()[::-1] for line in (target/'digests').read_text().splitlines())
    assert not exe.is_symlink() and hashlib.sha256(exe.read_bytes()).hexdigest() == hashes['cortex-cli']
    return str(exe)


def run(name, src):
    with tempfile.TemporaryDirectory() as tmp:
        home = str(Path(tmp).resolve())
        env = dict(HOME=home, TMPDIR=home, PATH=os.defpath, CORTEX_SRC=src,
                   CORTEX_HOME=home, HERMES_HOME=home, PYTHONDONTWRITEBYTECODE='1')
        if name == 'headless':
            env['ORACLE'] = oracle()
        path = 'port/'+name if name in ('cross_client','dashboard','learning','hermes') else 'parity/'+name
        if name == 'context':
            for module in ('package','contract','policy'):
                shutil.copy(ROOT/'research/preference'/(module+'.blood'), home)
            shutil.copy(ROOT/'tests/port/context.blood.in', Path(home)/'context.blood')
            compiler = shutil.which('blood')
            assert compiler, 'Blood compiler missing'
            result = locked([compiler,'test','--engine','vm','--timeout','60'], cwd=home,
                            capture_output=True, text=True, timeout=120)
            if 'executed=1 passed=1 failed=0 skipped=0 refused=0' not in result.stdout+result.stderr:
                sys.exit('preference fixture did not execute cleanly')
        else:
            result = locked([sys.executable, '-B', 'tests/'+path+'.py'], cwd=ROOT,
                            env=env, capture_output=True, text=True, timeout=120)
    if result.returncode:
        print(result.stderr, file=sys.stderr)
        raise SystemExit(f'FAIL {name}')
    print('PASS', name, flush=True)


if __name__ == '__main__':
    if not __debug__:
        sys.exit('assertions required')
    parser = argparse.ArgumentParser(description=__doc__)
    choices = [*PROBES.values(), 'batch', 'procedure_report', 'floor', 'cross_client', 'context', 'trace_stream', 'dashboard', 'learning', 'hermes']
    parser.add_argument('tests', nargs='*', help=', '.join(choices))
    args = parser.parse_args()
    os.umask(0o077)
    source = str(Path(os.environ['CORTEX_SRC']).resolve(strict=True))
    assert subprocess.check_output(['git','-C',source,'rev-parse','HEAD'], text=True).strip() == PIN
    subprocess.run(['git','-C',source,'diff','--quiet','HEAD'], check=True)
    for name in args.tests or choices:
        if name not in choices:
            parser.error('unknown fixture')
        run(name, source)
