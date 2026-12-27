"""Strictly isolated fallback; the real Hermes package is not on sys.path."""
from reader import ROOT,Path,subprocess,tempfile,json
import yaml,os,sys,shutil

with tempfile.TemporaryDirectory() as tmp:
    home=Path(tmp)
    src=Path(os.environ['CORTEX_SRC'])
    plugin=home/'plugins/cortex'
    plugin.mkdir(parents=True)
    (home/'.cortex-test-root').write_text('synthetic disposable root\n')
    for path in src.glob('*.py'):shutil.copyfile(path,plugin/path.name)
    sandbox=home/'sandbox'
    sandbox.mkdir()
    (sandbox/'yaml').symlink_to(Path(yaml.__file__).parent,target_is_directory=True)
    env=dict(HOME=tmp,HERMES_HOME=tmp,TMPDIR=tmp,CORTEX_HOME=str(home/'cortex'),PATH='',PYTHONPATH=str(sandbox),
        PYTHONDONTWRITEBYTECODE='1',CORTEX_MODEL_DIR=tmp+'/missing',CORTEX_PYDEPS=tmp+'/none',CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0')
    def preview(explicit=''):
        return json.loads(subprocess.check_output(['/bin/sh',ROOT/'packaging/adapter_preflight.sh',home,explicit],env={**env,'PATH':'/usr/bin:/bin'},timeout=10))
    for selected,preload in [('other','false'),('cortex','true')]:
        if selected=='cortex':shutil.copyfile(src/'plugin.yaml',plugin/'plugin.yaml')
        (home/'config.yaml').write_text(f'memory:\n  provider: {selected}\nplugins:\n  cortex:\n    background_preload: {preload}\n')
        proc=subprocess.run([sys.executable,'-B','-S',src/'scripts/verify_hermes_install.py','--json'],cwd=tmp,env=env,capture_output=True,text=True,timeout=20)
        assert proc.returncode==1 and proc.stdout,proc.stderr[-450:]
        report=json.loads(proc.stdout)
        assert not report['ok'] and not report['checks']['hermes_loader_finds_cortex']['ok']
        native=preview()
        assert not native['loader_verified']
        for key in ('config_selects_cortex','background_preload_enabled','plugin_files_present'):
            assert native[key]==report['checks'][key]['ok'],(key,native)
    for item in ('venv','hermes-agent/.venv','hermes-agent/venv','explicit'):
        path=home/item/'bin/python'
        path.parent.mkdir(parents=True)
        path.write_text('#!/bin/sh\nexit 77\n')
        path.chmod(0o700)
        user=str(path) if item=='explicit' else ''
        expected=subprocess.check_output(['/bin/bash','-c','source "$1"; cortex_find_hermes_python "$2"','check',src/'scripts/hermes_python.sh',user],env=env,cwd=tmp,text=True).strip()
        assert expected==str(path) and preview(user)['python_source']==item
    print('Two isolated verifier failures and six configuration checks, four interpreter priorities; no live loader')
