"""Compare two synthetic trees only. Require explicit roots, never discover a plugin."""
import os
import sys
from reader import ROOT, Path, tempfile, subprocess

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    a,b=home/'repo',home/'copy'
    oracle=Path(os.environ['CORTEX_SRC'])/'scripts/plugin_drift.py'
    env=dict(HOME=tmp,HERMES_HOME=tmp,PATH='',TMPDIR=tmp,PYTHONDONTWRITEBYTECODE='1')
    def run(cmd,*args):
        return subprocess.run([*cmd,*args],env=env,cwd=home,capture_output=True,timeout=10)
    native=[ROOT/'cortex-bin','--plugin-drift']
    roots=['--repo',a,'--deployed',b]
    def snapshot():
        return [(p,p.stat().st_mtime_ns,p.read_bytes()) for p in sorted(home.rglob('*')) if p.is_file()]
    def check(verdict,*opts):
        before=snapshot()
        ref=run([sys.executable,'-B',oracle],*roots,*opts)
        got=run(native,*roots,*opts)
        assert ref.stdout.startswith(verdict.encode()+b':'),ref.stderr
        assert (ref.returncode,ref.stdout,ref.stderr)==(got.returncode,got.stdout,got.stderr),(ref,got)
        assert snapshot()==before
    check('unreadable')
    a.mkdir();b.mkdir()
    check('unreadable')
    for name in ('zeta','alpha','epsilon'):
        (a/(name+'.py')).write_bytes(b'')
    check('behind','--limit','2','--samples','1')
    (a/'sub.py').mkdir();(b/'ignore.txt').write_text('unrelated')
    for name in ('alpha','epsilon','zeta'):
        (b/(name+'.py')).write_bytes(b'')
    check('current')
    (b/'new.py').write_text('synthetic')
    check('ahead')
    (b/'epsilon.py').write_bytes(b'changed\x00binary')
    (b/'alpha.py').unlink();(b/'zeta.py').unlink()
    check('behind');check('behind','--limit','0');check('behind','--samples','0')
    for args in ([],roots[:2],roots+['--unknown','1'],roots+['--samples','bad']):
        assert run(native,*args).returncode==2
    from dataclasses import asdict
    import importlib.util,json
    spec=importlib.util.spec_from_file_location('offline_closure',oracle.parent/'deploy_check.py')
    closure=importlib.util.module_from_spec(spec);sys.modules[spec.name]=closure;spec.loader.exec_module(closure)
    archives=[]
    for i in range(3):
        d=home/f'snapshot{i}';d.mkdir();archives.append(d)
        (d/'epsilon.py').write_bytes(b'old' if i else b'recent')
        (d/'alpha.py').write_bytes(b'prior')
    def modules(d):return {p.name:p.read_bytes() for p in d.glob('*.py') if p.is_file()}
    def history():
        before=snapshot()
        ref=closure.classify(modules(b),modules(a),lambda name:[(f'v{i}',modules(d).get(name,b'')) for i,d in enumerate(archives)])
        cmd=[ROOT/'cortex-bin','--module-history',a,b]
        for i,d in enumerate(archives):cmd.extend([f'v{i}',d])
        got=run(cmd)
        assert got.returncode==0 and json.loads(got.stdout)==json.loads(json.dumps(asdict(ref))),(ref,got)
        assert snapshot()==before
    history()
    (b/'epsilon.py').write_bytes(b'old');(b/'alpha.py').write_bytes(b'prior')
    (b/'zeta.py').write_bytes(b'house');history()
    (b/'epsilon.py').write_bytes(b'recent');history()
    assert run([ROOT/'cortex-bin','--module-history',a,b,'v1',archives[0],'v1',archives[1]]).returncode==2
    alias=home/'alias'
    alias.symlink_to(b,target_is_directory=True)
    for path in (str(alias),str(alias)+'/'):
        assert run(native,*roots[:3],path).returncode==2
    (b/'alias.py').symlink_to(a/'alpha.py')
    p=run(native,*roots)
    assert p.returncode==2 and not p.stdout and not p.stderr
    (b/'alias.py').unlink();(b/'link.py').hardlink_to(a/'alpha.py')
    assert run(native,*roots).returncode==2
    print('Synthetic module drift: four verdicts, mixed changes, limits, samples, read-only and unsafe path refusals passed')
