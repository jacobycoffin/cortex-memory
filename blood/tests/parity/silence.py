"""Replay a pinned synthetic cohort. No database or model discovery."""
import os
import sqlite3
import sys
from hashlib import sha256
from reader import ROOT, read, json, subprocess
from lifecycle import fixture

pin='7a43be7987b98aabce69f6f49541b3f5359fef2a80d0c2a33def8a1338c3b8ac'
labels=(ROOT/'tests/parity/fixtures/frozen.json').read_bytes()
assert sha256(labels).hexdigest()==pin
with fixture() as (s,db,c):
    home=db.parent
    env=dict(HOME=str(home),PATH='',HERMES_HOME=str(home),CORTEX_HOME=str(home),
             CORTEX_SEMANTIC_WEIGHT='0',CORTEX_MODEL_DIR=str(home/'none'),CORTEX_LIVE_DISCOVERY='0')
    for i,doc in enumerate(json.loads((ROOT/'fixture.json').read_text())['documents']):
        subprocess.run([ROOT/'cortex-bin','--write-db',db,'remember',f'doc-{i}',doc],env=env,capture_output=True,check=True)
    with c:
        c.execute("UPDATE memories SET approval_state='operator_approved'")
    before=c.serialize()
    cases=home/'synthetic.jsonl'
    cases.write_text(''.join(json.dumps(dict(case_id=str(i),query=q,relevant_memory_ids=[mid] if mid else []))+'\n'
                             for i,(q,mid) in enumerate(json.loads(labels))))
    def oracle(name,*args):
        clone=home/(name+'.db')
        dest=sqlite3.connect(clone)
        c.backup(dest)
        dest.close()
        return subprocess.check_output([sys.executable,'-B',os.path.join(os.environ['CORTEX_SRC'],'scripts',name+'.py'),
            '--db',clone,'--set',cases,'--k','6',*args],env=env,cwd=home,timeout=35,text=True)
    scores=home/'scores.json'
    out=oracle('calibrate_abstention','--json',scores)
    sample=json.loads(scores.read_text())
    command=[ROOT/'cortex-bin','--calibrate-silence',db,pin]
    native=json.loads(subprocess.check_output(command,env=env,input=labels,timeout=20))
    expected=[[float(x) for x in line.split()] for line in out.splitlines()[-9:]]
    actual=[row[:3]+[round(row[3],3)] for row in native['thresholds']]
    assert native['cases']==len(sample) and native['hits']==sum(x['hit'] for x in sample),(native,out)
    assert actual==expected,(actual,expected)
    bad=subprocess.run(command,input=labels+b' ',env=env,capture_output=True)
    assert bad.returncode==2 and not bad.stdout
    features=home/'features.json'
    result=oracle('abstention_features','--out',features)
    rows=json.loads(features.read_text())
    for line in result.splitlines()[-5:]:
        name,_,score,*_=line.split()
        data=[[row[name],row['hit']] for row in rows]
        auc,=read(db,'abstention-auc',json.dumps(data))
        assert f'{auc:.3f}'==score,(name,auc,score)
    assert before==c.serialize()
    with c:
        c.execute("UPDATE memories SET scope_json=json_object('channel','sandbox')")
    withheld=json.loads(subprocess.check_output(command,env=env,input=labels,timeout=20))
    assert withheld['hits']==0 and all(x[1]==len(sample) and x[2]==0 for x in withheld['thresholds'])
    print('Frozen cohort: paired nine suppression thresholds and five feature AUCs, changed input rejected')
