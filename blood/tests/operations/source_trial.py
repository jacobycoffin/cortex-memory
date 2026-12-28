"""Use only a disposable repository, never run a hook."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

BLOOD = Path(__file__).resolve().parents[2]
script = BLOOD / 'packaging/source_trial.sh'

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    (root / '.cortex-test-root').write_text('synthetic disposable root\n')
    repo, plugin = root / 'repo', root / 'plugin'
    repo.mkdir()
    plugin.mkdir()
    env = dict(PATH='/usr/bin:/bin', HOME=str(root), GIT_CONFIG_NOSYSTEM='1',
               GIT_CONFIG_GLOBAL='/dev/null', GIT_ALLOW_PROTOCOL='')

    def run(*args, ok=True):
        result = subprocess.run(args, cwd=repo, env=env, text=True, capture_output=True, timeout=10)
        assert (result.returncode == 0) == ok, (args, result.stderr)
        return result.stdout.strip()

    def commit():
        run('git', 'add', '.')
        run('git', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@invalid.example',
            'commit', '-qm', 'fixture')
        return run('git', 'rev-parse', 'HEAD')

    run('git', 'init', '-q')
    (repo / '.githooks').mkdir()
    hook = repo / '.githooks/pre-push'
    shutil.copy2(BLOOD.parent / '.githooks/pre-push', hook)
    for name in ('current.py', 'old.py', 'edited.py'):
        for folder in (repo, plugin):
            (folder / name).write_text('v=1\n')
    old = commit()
    (repo / 'old.py').write_text('v=2\n')
    commit()
    (plugin / 'edited.py').write_text('v=3\n')
    (plugin / 'extra.py').write_text('v=4\n')
    rows = [json.loads(line) for line in run(script, 'history', root).splitlines()]
    assert len(rows) == 4
    assert any(row.get('behind') == [['old.py', old, 1]] for row in rows)
    assert any(row.get('at_head') == ['current.py'] for row in rows)
    assert any(row.get('divergent') == ['edited.py'] for row in rows)
    assert any(row.get('live_only') == ['extra.py'] for row in rows)
    run(script, 'hook-install', root)
    assert run('git', 'config', '--local', 'core.hooksPath') == '.githooks'
    run(script, 'hook-install', root, ok=False)
    run(script, 'hook-undo', root)
    run('git', 'config', '--local', 'core.hooksPath', ok=False)
    run('git', 'config', '--local', 'core.hooksPath', 'other')
    for action in ('hook-install', 'hook-undo'):
        run(script, action, root, ok=False)
    assert run('git', 'config', '--local', 'core.hooksPath') == 'other'
    print('PASS Git history and reversible disposable hook selection')
