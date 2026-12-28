"""Focused disposable-store integration for --relations."""
from lifecycle import fixture, module, json, subprocess, ROOT
from reader import read as operator_read


def run(db, op, *args, reject=False):
    result = subprocess.run([ROOT/'cortex-bin', '--relations', db, op, *args],
                            env={'HOME': str(db.parent), 'PATH': ''}, capture_output=True, timeout=15)
    assert result.returncode == int(reject) and not result.stderr, (op, result.returncode, result.stderr)
    if reject:
        assert not result.stdout
        return
    return json.loads(result.stdout)


def add(s, label):
    return s.add_memory(f'The synthetic {label} compiler builds the orchard package.',
                        source_type='benchmark', source_category='TOOL_VERIFIED',
                        approval_state='operator_approved', storage_policy='explicit')[0]


def cases(s, db, c):
    def read(op, *args):
        before = c.serialize()
        value = run(db, op, *args)
        assert c.serialize() == before
        return value

    def write(op, *args, reject=False):
        before = c.serialize()
        value = run(db, op, *args, '--apply', reject=reject)
        if reject:
            assert c.serialize() == before
        return value

    a,b = sorted([add(s,'alpha'),add(s,'beta')])
    stamp = '2001-01-01T00:00:00+00:00'
    assert read('neighbors',a) == []
    run(db,'adopt',stamp,reject=True)
    write('adopt',stamp)
    for key, expected in [('one',1),('one',0),('two',1)]:
        assert write('witness',b,a,'related','co_used',key)[0]['added']==expected
    assert read('neighbors',a)==[]
    assert len(operator_read(db,'association',a))==1
    assert read('explain',b,a)[0]['witnesses']=={'co_used':2}
    write('witness',a,b,'related','co_retrieval','three')
    assert read('neighbors',a)[0]['scoring']==1
    assert len(operator_read(db,'association',a))==2
    write('feedback',b,a,'unrelated')
    assert not read('neighbors',a)
    assert len(operator_read(db,'association',a))==1
    write('witness',a,b,'related','co_used','four',reject=True)
    write('feedback',a,b,'related')
    assert read('neighbors',a)[0]['weight']==0.8
    write('release',a,b,'related','reviewer')
    assert module('edge_quarantine').released(s,a,b,'related')
    with c:
        c.execute('UPDATE edges SET last_reinforced_at=?',(stamp,))
    at='2001-05-01T00:00:00+00:00'
    assert read('plan',at)==[{'planned':1}]
    for _ in range(2):
        write('fade',at)
        assert c.execute('SELECT weight FROM edges').fetchone()[0]==0.4
    with c:
        c.execute('UPDATE edges SET weight=.3')
    write('restore','decay',reject=True)
    with c:
        c.execute('UPDATE edges SET weight=.4')
    assert write('restore','decay')==[{'restored':1}]
    assert c.execute('SELECT weight FROM edges').fetchone()[0]==0.8
    for name in ['alpha','beta']:
        write('node',name,name.title(),'person')
        write('alias',name,'Common')
    assert all(r['ambiguous'] for r in read('resolve','common'))
    write('attach','common',a,reject=True)
    write('alias','alpha','The Copper_Bird')
    assert read('resolve','copper-bird')[0]['id']=='alpha'
    write('attach','copper bird',a)
    write('assert','beta','alpha','works_with','operator observation')
    write('assert','alpha','beta','works_with','confirmed')
    profile=read('profile','alpha')[0]
    assert profile['facts']==1 and len(profile['relations'])==1
    write('retract','beta','alpha','works_with')
    assert not read('profile','alpha')[0]['relations']
    def preview():
        return read('preview','alpha','beta')[0]['digest']
    old=preview()
    write('alias','alpha','copper bird')
    write('merge','alpha','beta','reviewer',old,reject=True)
    write('merge','alpha','beta','',preview(),reject=True)
    write('node','service','Build Service','service')
    conflict=read('preview','alpha','service')[0]
    assert conflict['kind_conflict']
    write('merge','alpha','service','reviewer',conflict['digest'],reject=True)
    merged=write('merge','alpha','beta','reviewer',preview())[0]
    assert merged['memories_touched']==1 and read('resolve','copper bird')[0]['id']=='beta'
    assert module('entity_merge').history(s)[0]['merge_id']==merged['merge_id']
    with c:
        c.execute("UPDATE memories SET entities_json='[]' WHERE id=?",(a,))
    write('undo',merged['merge_id'],reject=True)
    with c:
        c.execute('UPDATE memories SET entities_json=? WHERE id=?',('["beta"]',a))
    write('undo',merged['merge_id'])
    write('undo',merged['merge_id'],reject=True)
    assert read('resolve','copper bird')[0]['id']=='alpha'
    assert read('profile','alpha')[0]['facts']==1
    existing=module('topic_nodes').create(s,[a,b],name='seed')
    assert write('topic','orchard',a,b,a)[0]['topic_id']==existing.topic_id
    assert read('topics',a)[0]['size']==2
    write('topic','invalid',a,'missing',reject=True)
    assert write('topic','singleton',a)[0]['size']==1
    assert write('topic','rename',a)[0]['size']==1
    with c:
        c.execute("INSERT INTO tool_executions VALUES('exec','one','build','','hammer','[]',1,NULL,NULL,?)",(stamp,))
    write('link',a,'exec')
    assert read('tools',a)[0]['tool']=='hammer'
    write('unlink',a,'exec')
    assert not read('tools',a)
    for i in range(1,5):
        write('outcome','build','hammer','failure' if i==4 else 'success',f'2001-01-0{i}T00:00:00+00:00')
        actual=read('prefer','build')[0]
        assert actual['verdict']==module('tool_preference').prefer(s,'build').verdict
        assert bool(actual['tool'])==(i==3)
    write('arguments','build','success','--token','no',reject=True)
    for result in ['success','failure']:
        counts=write('arguments','build',result,'--output','file')
    assert counts[0]['mixed']==1
    assert len(module('argument_memory').recall(s,'build').mixed)==1
    diff=read('diff',a,b)[0]
    assert diff['structural_loss'] and diff['text_loss']
    write('absorb',a,b,'reviewer',diff['digest'],reject=True)
    src=add(s,'standalone')
    dst=s.add_memory('The synthetic standalone compiler builds the orchard package. It runs on weekends.',
                     source_type='benchmark',source_category='TOOL_VERIFIED',
                     approval_state='operator_approved',storage_policy='explicit')[0]
    diff=read('diff',dst,src)[0]
    assert not diff['structural_loss'] and not diff['text_loss']
    mid=write('absorb',dst,src,'reviewer',diff['digest'])[0]['merge_id']
    assert c.execute('SELECT state FROM memories WHERE id=?',(src,)).fetchone()[0]=='superseded'
    write('unmerge',mid)
    assert c.execute('SELECT state FROM memories WHERE id=?',(src,)).fetchone()[0]=='active'
    write('unmerge',mid,reject=True)
    learning(c,a,b,read,write)
    with c:
        c.execute("UPDATE memories SET scope_json=? WHERE id=?",('{"channel":"private"}',b))
    assert not read('neighbors',a) and [x['name'] for x in read('topics',a)]==['rename']
    write('feedback',a,b,'related',reject=True)
    with c:
        c.execute('CREATE TABLE legal_holds(memory_id TEXT PRIMARY KEY,released_at TEXT)')
        c.execute('INSERT INTO legal_holds VALUES(?,NULL)',(a,))
    write('attach','alpha',a,reject=True)


def learning(c,a,b,read,write):
    text='The orchard compiler uses 3 workers'
    for i,sid in enumerate(['first','first','second','third']):
        with c:
            c.execute("""INSERT INTO episodes(session_id,user_content,assistant_content,created_at,content_hash)
                         VALUES(?,?,'synthetic','2001-01-01',?)""",(sid,text if i<3 else text.replace('3','4'),str(i)))
        result=read('episode',text)[0]
        assert result['verdict']==['insufficient','insufficient','review','conflicting'][i]
    for i,sid in enumerate(['first','first','second']):
        with c:
            for uid in (a,b):
                c.execute("""INSERT INTO usage_records(usage_id,task_id,memory_id,session_id,used,outcome,created_at)
                    VALUES(?,?,?,?,1,'validated','2001-01-01')""",(str(i)+uid,str(i),uid,sid))
        assert bool(read('co-use',a))==(i==2)
    write('feedback',a,b,'unrelated')
    assert not read('co-use',a)
    write('feedback',a,b,'related')
    with c:
        c.execute("UPDATE usage_records SET outcome='corrected' WHERE task_id='0'")
    assert not read('co-use',a)
    for i,sid in enumerate(['first','first','second','third','fourth']):
        with c:
            steps=json.dumps([{'tool':t,'success':True} for t in ['read','build']])
            c.execute("""INSERT INTO tool_workflows VALUES(?,?,'build','orchard',?,?,'chain',?,NULL,'2001-01-01')""",
                      (str(i),sid,str(i),steps,int(i!=4)))
        assert bool(read('workflow','build','orchard'))==(i==3)
    assert not read('workflow','build','other')


if __name__=='__main__':
    with fixture() as args:
        cases(*args)
    print('PASS: disposable relation writes, undo, gates and independent outcomes')
