"""Never expose the pinned shell scripts to systemctl, user homes, or network tools."""
import os,sys,shutil,subprocess,tempfile
from reader import ROOT,Path,isolate

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    tools=home/'tools'
    tools.mkdir()
    for name in 'bash cp chmod mkdir dirname basename rm mv cmp grep date mktemp cat sed tr head awk'.split():
        (tools/name).symlink_to(shutil.which(name))
    src=Path(os.environ['CORTEX_SRC'])/'scripts'
    native=ROOT/'packaging/offline_lifecycle.sh'
    env=dict(HOME=tmp,TMPDIR=tmp,PATH=str(tools),XDG_CONFIG_HOME=str(home/'config'),PYTHONDONTWRITEBYTECODE='1',
        PYTHON_BIN=sys.executable,CORTEX_INSTALL_AUTO_JUDGE_TIMER='0',CORTEX_MODEL_DIR=tmp+'/none',
        CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0',CORTEX_PRELOAD='0')
    def oracle(script,*args,**extra):
        return subprocess.run(['/bin/bash',src/script,*args],env={**env,**extra},cwd=tmp,capture_output=True,text=True,timeout=60)
    def package(script,*args,ok=True):
        p=subprocess.run(['/bin/sh',script,*args],cwd=tmp,env={**env,'PATH':'/usr/bin:/bin'},capture_output=True,text=True,timeout=12)
        assert (p.returncode==0)==ok,(p.stdout,p.stderr)
        return p.stdout.strip()
    for flag in ('','claude-code','hermes','invalid'):
        for claude,hermes in [('0','0'),('0','1'),('1','0'),('1','1')]:
            extra=dict(CLAUDECODE=claude,HERMES_SESSION_ID='test' if hermes=='1' else '')
            result=oracle('install.sh','--detect','--agent='+flag,**extra)
            choice=package(native,'detect',flag,claude,hermes,'0','0',ok=result.returncode==0)
            if not result.returncode:assert 'Agent: '+choice+' (' in result.stdout,result.stdout
    smoke=oracle('smoke_install_upgrade.sh')
    assert smoke.returncode==0 and 'upgrade smoke test passed' in smoke.stdout,(smoke.stdout[-180:],smoke.stderr[-270:])
    target=home/'copy'
    target.mkdir()
    code=target/'plugins/cortex'
    data=target/'cortex'
    data.mkdir()
    marker=data/'cortex.db'
    store=isolate(tmp)(marker)
    store.close()
    saved=marker.read_bytes()
    for i in range(2):
        result=oracle('install_local.sh',HERMES_HOME=str(target))
        assert result.returncode==0 and (code/'plugin.yaml').is_file(),result.stderr
        assert marker.read_bytes()==saved
    assert len(list((target/'backups').iterdir()))==1
    assert oracle('uninstall_local.sh',HERMES_HOME=str(target)).returncode==0
    assert not code.exists() and marker.read_bytes()==saved
    root=home/'native'
    root.mkdir(mode=0o700)
    (root/'.cortex-test-root').write_text('synthetic disposable root\n')
    db=root/'cortex.db'
    db.write_bytes(saved)
    for i in range(2):
        package(ROOT/'packaging/install_local.sh',root)
        assert (root/'package/cortex-bin').is_file() and db.read_bytes()==saved
    backup=root/'package.detached'
    backup.symlink_to(root/'missing')
    package(native,'detach',root,ok=False)
    assert backup.is_symlink() and (root/'package/cortex-bin').is_file()
    backup.unlink()
    assert package(native,'detach',root)=='detached'
    assert not (root/'package').exists() and (backup/'cortex-bin').is_file() and db.read_bytes()==saved
    package(native,'detach',root,ok=False)
    print('16 installer choices, pinned smoke, repeat install and uninstall preserve data; native detach retains binary')
