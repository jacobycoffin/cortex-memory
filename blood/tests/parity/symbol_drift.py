"""Compare explicitly supplied non-Git snapshots without importing their code."""
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

oracle = Path(os.environ['CORTEX_SRC']) / 'scripts/check_live_drift.py'
binary = Path.cwd() / 'cortex-bin'
with TemporaryDirectory() as tmp:
    repo, plugin = Path(tmp)/'repo', Path(tmp)/'plugin'
    env = dict(HOME=tmp, PATH='', CORTEX_REPO=str(repo), CORTEX_LIVE_PLUGIN=str(plugin))
    def native(*args):
        return sp.run([binary, '--symbol-drift', *args], cwd=tmp, env=env, capture_output=True, timeout=10)
    def compare(code):
        old = sp.run([sys.executable, '-B', oracle], cwd=tmp, env=env, capture_output=True, timeout=10)
        new = native(repo, plugin)
        assert old.returncode == new.returncode == code and old.stdout == new.stdout, (old,new)
        assert not old.stderr and not new.stderr
    def refuse(*args):
        p = native(*args)
        assert p.returncode == 2 and not p.stdout and not p.stderr, p
    compare(2)
    plugin.mkdir()
    compare(2)
    repo.mkdir()
    compare(0)
    body = '# def phantom():\nclass Tower:\n    @staticmethod\n    async def amber():\n        def inner(): pass\n        return inner\n    def basin(self): pass\n    class Hidden:\n        def hidden(self): pass\nasync def moved(): pass\nraise RuntimeError()\n'
    (plugin/'tower.py').write_text(body)
    (plugin/'tower').mkdir()
    (plugin/'tower/x.py').write_text('class Extra: pass\ndef alert(): pass\ndef alert(): pass\n')
    for skip in ('tests','__pycache__','node_modules','vendor'):
        (plugin/skip).mkdir()
        (plugin/skip/'a.py').write_text('def absent(): pass\n')
    compare(1)
    (repo/'other.py').write_text('class Other:\n    def basin(self): pass\ndef moved(): pass\n')
    compare(1)
    (repo/'renamed.py').write_text('class Tower: pass\nasync def amber(): pass\nclass Extra: pass\ndef alert(): pass\n')
    compare(0)
    assert (plugin/'tower.py').read_text() == body
    refuse(); refuse('repo',plugin)
    bad = plugin/'unsafe.py'
    for content in (b'"""\ndef phantom(): pass\n"""', b'\x00', b'\xff', b'def ghp_'+b'x'*36+b'(): pass'):
        bad.write_bytes(content)
        refuse(repo,plugin)
    bad.unlink()
    bad.symlink_to(repo, target_is_directory=True)
    refuse(repo,plugin)
    bad.unlink()
    os.link(repo/'other.py',bad)
    refuse(repo,plugin)
    bad.unlink()
    (repo/'.git').mkdir()
    refuse(repo,plugin)
print('Symbol drift: six pinned output/exit pairs, explicit trees only; unsafe inputs refused')
