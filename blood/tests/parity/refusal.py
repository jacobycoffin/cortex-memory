"""Only invented inputs; compare complete receipts and snapshots, never print payloads."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

samples = ['sk-'+'x'*32, 'pk-'+'z'*20, 'rk-'+'a'*30, 'AKIA'+'B'*16,
           'ASIA'+'C'*16, 'gh'+'p_'+'d'*36, 'github_'+'pat_'+'e'*22,
           'xox'+'b-'+'f'*10, 'AI'+'za'+'g'*35, 'ey'+'J'+'b'*8+('.'+'c'*8)*2,
           'Bearer '+'v'*16, '-----BEGIN '+'OPENSSH PRIVATE KEY-----',
           'the client secret is '+'h'*10, 'password is stored in vault but pin is '+'8'*4,
           'api_key='+'q'*11, 'access_token: '+'s'*12, 'https://fake:'+'n'*12+'@invalid.test']
values = [v for s in samples for v in (s,'DiscardThisProse '+s)]
safe = 'The password is stored in the vault and the api key was rotated on Friday.'

def invoke(*args, data='', code=0):
    p = subprocess.run(['./cortex-bin', *args], text=True, input=data, capture_output=True)
    assert p.returncode == code and not p.stderr, p.returncode
    return p.stdout


def rpc(op,uid,text):
    request = dict(jsonrpc='2.0', id='NeverEchoRequest', method='tools/call',
                   params=dict(name='memory_change',arguments=dict(operation=op,uid=uid,value=text)))
    out = json.loads(invoke('--mcp', data=json.dumps(request)+'\n'))
    assert out == {'jsonrpc':'2.0','id':None,'result':{'content':[{'type':'text',
                   'text':'Error executing tool memory_change: REFUSED'}],'isError':True}}

if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        log = Path(tmp)/'events'
        os.environ.update(CORTEX_BLOOD_LOG=str(log),CORTEX_BLOOD_SCOPE='demo',CORTEX_BLOOD_WRITES='yes')
        assert invoke(log,'remember','demo','prior',safe) == 'OK\n'
        before = log.read_bytes()
        count = 0
        for i,value in enumerate(values):
            for op,uid in [('remember','NeverEchoMemory'),('correct','prior')]:
                assert invoke(log,op,'demo',uid,value,code=1) == 'REFUSED\n', i
                rpc(op,uid,value)
                count += 2
        rpc('remember',samples[0],safe)
        rpc('correct','prior','prefix\x00'+samples[0])
        count += 2
        assert log.read_bytes() == before + b'REFUSED\n'*count
        assert invoke(log,'history','demo','prior') == 'REV\ttrue\t'+safe+'\n'
        assert invoke(log,'correct','demo','prior','The lamp is orange.') == 'OK\n'
        batch = ''.join('remember\tdemo\tnew\t'+v+'\n' for v in values)+'active\tdemo\t-\t-\n'
        assert invoke(data=batch) == 'REFUSED\n'*len(values)
        print('TSV/CLI/MCP receipts:',count,'stream:',len(values),'unchanged history, safe controls PASS')
