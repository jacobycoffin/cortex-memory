"""Offline template audit. Execute ONLY the pinned sed pipelines, never an installer."""
from pathlib import Path
from hashlib import sha256
import configparser
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

root=Path(__file__).resolve().parents[2]
source=Path(os.environ['CORTEX_SRC'])
pin='d084c8c95cda32f751a461fd72f43150e3ccfbcd'
assert subprocess.check_output(['git','-C',source,'rev-parse','HEAD'],text=True).strip()==pin
scripts=source/'scripts'

def pinned(name):
    return subprocess.check_output(['git','-C',source,'show',pin+':scripts/'+name],text=True)

def native(data,reject=False):
    result=subprocess.run([root/'cortex-bin','--unit-audit',json.dumps(data)],env={'PATH':''},capture_output=True,timeout=6)
    if reject:
        assert result.returncode==2 and not result.stdout
        return
    assert result.returncode==0 and not result.stderr,data['name']
    return json.loads(result.stdout)

with tempfile.TemporaryDirectory() as tmp:
    scratch=Path(tmp)
    tools=scratch/'tools'
    tools.mkdir()
    (tools/'sed').symlink_to(shutil.which('sed'))
    env=dict(HOME=tmp,HERMES_HOME=tmp,PATH=str(tools),TMPDIR=tmp)
    # The explicit interpreter branch must return immediately, never discover a launcher.
    helper=pinned('hermes_python.sh')+'\ncortex_find_hermes_python "$1"\n'
    python=subprocess.check_output(['/bin/bash','-c',helper,'offline',sys.executable],env=env,text=True).strip()
    assert python==sys.executable
    count=0
    for service,suffix in [('sleep','sleep_timer'),('auto-judge','auto_judge_timer'),('vault-index','vault_timer'),
                           ('dashboard','dashboard_service'),('serve','cortex_serve')]:
        name='cortex-'+service+'.service.in'
        template=pinned(name)
        file=scratch/name
        file.write_text(template)
        original=pinned('install_'+suffix+'.sh')
        # Extract one pinned substitution command and redirect its input to
        # the disposable fixture; never execute a service, install, or write step.
        script=original[original.rindex('\nsed \\\n')+1:]
        script=script[:script.index(' >')]
        script=script[:script.rindex('\n')]+ '\n  "$SERVICE_TEMPLATE"'
        assert script.startswith('sed ') and not any(x in script for x in ('systemctl','install ','curl ',' >','mkdir'))
        helpers=''
        for fn in ('escape_sed','escape_sed_replacement'):
            marker=fn+'() {'
            if marker in original:
                start=original.index(marker)
                helpers+=original[start:original.index('\n}',start)+2]+'\n'
        for port in (8090,18100):
            home=tmp+'/sandbox'+str(port)
            binary=str(root/'.blood/rust-target/debug/cortex-rs') if service=='serve' else python
            data=dict(name=name,template=template,home=home,binary=binary,port=port,
                      vault=home+'/notes',settings=home+'/settings')
            runenv=dict(env,HERMES_HOME=home,BIN=binary,PYTHON_BIN=python,PORT=str(port),
                        VAULT_PATH=data['vault'],ENV_FILE=data['settings'],SERVICE_TEMPLATE=str(file),
                        hermes_replacement=home,python_replacement=python)
            rendered=subprocess.check_output(['/bin/bash','-eu','-c',helpers+script],env=runenv,cwd=tmp)
            expected=native(data)
            assert expected['sha256']==sha256(rendered).hexdigest() and expected['bytes']==len(rendered)
            assert '@@' not in rendered.decode()
            count+=1
        for path in ('relative','/tmp/../other',tmp+'%i',tmp+'\nline',tmp+'"'):
            native(dict(data,home=path),True)
        native(dict(data,template=template+' '),True)
        native(dict(data,port=65536),True)
        if service in ('dashboard','serve'): continue
        name='cortex-'+service+'.timer'
        timer=pinned(name)
        config=configparser.ConfigParser(interpolation=None)
        config.optionxform=str
        config.read_string(timer)
        report=native(dict(data,name=name,template=timer))
        assert report['directives']==[k+'='+v for k,v in config['Timer'].items()]
        assert report['sha256']==sha256(timer.encode()).hexdigest()
        native(dict(data,name=name,template=timer.replace('Persistent=true','Persistent=false')),True)
        count+=1
    print(count,'offline template/installer rendering comparisons; altered inputs refused, no units installed')
