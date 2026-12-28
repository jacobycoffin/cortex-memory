"""Focused synthetic lifecycle regression suite, including the no-chat control."""
import os
from pathlib import Path
import runpy
import traceback
from unittest.mock import patch

if __name__ == '__main__':
    failures=[]
    for test in ('strand','lifecycle_reviews','night','forget_review','prune_limits','pruning_cli','proposal_cli','sleep_cycle','lifecycle',
                 'forget_impact','pruning_transport','retention','derivations'):
        with patch.dict(os.environ):
            try:
                runpy.run_path(str(Path(__file__).with_name(test+'.py')),run_name='__main__')
            except Exception:
                traceback.print_exc()
                failures.append(test)
    if failures:
        raise SystemExit('failed lifecycle fixtures: '+', '.join(failures))
