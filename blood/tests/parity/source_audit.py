"""Two commits in a disposable repository only. Never run a hook or push."""
from reader import ROOT,Path,json,subprocess,tempfile
import os
import sys
with tempfile.TemporaryDirectory() as tmp:
    root=Path(tmp)
    (root/'.cortex-test-root').write_text('synthetic disposable root\n')
    repo,plugin=root/'repo',root/'plugin'
    repo.mkdir();plugin.mkdir()
    env=dict(PATH='/usr/bin:/bin',HOME=tmp,TMPDIR=tmp,GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL='/dev/null',GIT_ALLOW_PROTOCOL='',PYTHONDONTWRITEBYTECODE='1')
    scripts=Path(os.environ['CORTEX_SRC'])/'scripts'
    def run(*args):return subprocess.check_output(args,cwd=repo,env=env,text=True,timeout=12)
    def commit():
        run('git','add','.')
        run('git','-c','user.name=Fixture','-c','user.email=fixture@invalid.example','commit','-qm','fixture')
    run('git','init','-q')
    (repo/'.githooks').mkdir()
    hook=repo/'.githooks/pre-push'
    hook.write_text('#!/bin/sh\nexit 1\n')
    for name in ('old','new','patch'):
        for folder in (repo,plugin):(folder/(name+'.py')).write_text(name+'=1\n')
    commit()
    (repo/'old.py').write_text('old=2\n')
    commit()
    def check(gate):
        target=json.loads(run(sys.executable,'-B',scripts/'deploy_plugin.py','audit','--repo',repo,'--plugin',plugin,'--ref','HEAD'))
        expected={k:len(v) if isinstance(v,list) else v for k,v in target.items() if k!='note'}
        expected['gate_configured']=gate
        actual=json.loads(run('/bin/sh',ROOT/'packaging/source_audit.sh',root))
        assert actual==expected,(actual,expected)
    check(False)
    (plugin/'patch.py').write_text('patch=3\n')
    (plugin/'local.py').write_text('local=4\n')
    check(False)
    run('/bin/bash',scripts/'install_git_hooks.sh')
    assert hook.stat().st_mode&0o111 and run('git','config','--local','--get','core.hooksPath').strip()=='.githooks'
    check(True)
    (plugin/'alias.py').symlink_to(plugin/'patch.py')
    rejected=subprocess.run(['/bin/sh',ROOT/'packaging/source_audit.sh',root],env=env,capture_output=True)
    assert rejected.returncode==2 and not rejected.stdout
    print('Paired committed, older, box-only and patched sources; isolated hook configuration detected, alias refused')
