"""Real signals, not canned lab scores. Authorize only global records."""
import os
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'lab.db'
    s = isolate(home)(db)
    c = s._conn
    db.chmod(0o600)
    env = dict(HOME=home,PATH='',CORTEX_BLOOD_TRACE='stderr',CORTEX_BLOOD_MODEL=os.environ['CORTEX_BLOOD_MODEL'],
               CORTEX_ORT_LIB=os.environ['CORTEX_ORT_LIB'])
    def add(body,scope=None):
        return s.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',
                            approval_state='operator_approved',storage_policy='explicit',scope=scope)[0]
    def lab(query,mode='bge-graph',fail=False):
        before=c.execute('pragma data_version').fetchone()[0]
        p=subprocess.run([ROOT/'cortex-bin','--recall-lab',db,mode,query],env=env,text=True,capture_output=True,timeout=20)
        assert before==c.execute('pragma data_version').fetchone()[0]
        assert p.returncode==int(fail),(p.returncode,p.stderr)
        if fail:
            assert not p.stdout
            return
        result=json.loads(p.stdout)
        assert isinstance(result,dict),result
        audit=json.loads(p.stderr)
        assert audit['surface']=='lab' and len(audit['trace_id'])==32
        assert all(row['reason'] and isinstance(row['score'],(float,int)) for row in audit['candidates'])
        assert query not in p.stderr and hidden not in p.stderr and ride not in p.stderr
        assert sum(x['decision']=='selected' for x in audit['candidates'])==int(result['id'] is not None)
        trace=result['trace']
        assert set(trace)=={'score','reason','injected','outcome'} and not trace['injected'] and trace['outcome']=='unknown'
        return result
    ride=add('My automobile requires gasoline.')
    hidden=add('The car needs fuel.',{'channel':'blue'})
    assert lab('car needs fuel')['id']==ride
    assert lab('car needs fuel','bge')['trace']['score']<lab('car needs fuel')['trace']['score']
    old=add('The cedar workshop keeps lanterns at bay two.')
    new=add('The cedar workshop keeps lanterns at bay five.')
    c.execute("update memories set subject='cedar',predicate='location',valid_from='2020-01-01' where id=?",(old,))
    c.execute("update memories set subject='cedar',predicate='location',valid_from='2021-01-01' where id=?",(new,))
    c.commit()
    query='cedar workshop lanterns'
    assert lab(query)['id'] not in (old,new,hidden)
    c.execute('update memories set supersedes_id=? where id=?',(old,new));c.commit()
    assert lab(query)['id']==new
    assert s.add_edge(new,ride,'related',evidence_type='manual',explanation='Synthetic pair')
    assert lab(query)['id']==new
    c.execute("update memory_recall_memberships set revoked_at='2024-01-01' where memory_id=?",(new,));c.commit()
    assert lab(query)['id'] not in (old,new,hidden)
    env['CORTEX_BLOOD_MODEL']=home+'/missing'
    lab(query,fail=True)
    s.close()
    print('SQLite lab: BGE-only paraphrase, graph ablation, scoped exclusion, typed conflict, correction, revocation, missing model passed')
