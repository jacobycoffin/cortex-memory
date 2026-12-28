"""Offline private-store controls. Compare receipts through the pinned readers."""
import hashlib
import json
import subprocess

from lifecycle import fixture, module, add, ROOT

binary = ROOT/'cortex-bin'


def run(*args, deny=False):
    p = subprocess.run([binary, *args], capture_output=True, timeout=10,
                       env=dict(HOME=str(db.parent), PATH='', CORTEX_BLOOD_DB=str(db)))
    assert p.returncode == int(deny) and not p.stderr, (args[0], args[2], p.returncode)
    if deny:
        assert not p.stdout
    else:
        return p.stdout


def privacy(*args, deny=False):
    out = run('--privacy', db, *args, deny=deny)
    if not deny:
        assert b'lantern' not in out
        return json.loads(out)


with fixture() as (store, db, c):
    legal = module('legal_hold')
    suppress = module('suppression')
    a, b = [add(store, f'The {color} lantern lights the pier.') for color in ('gold','violet')]
    privacy('hold','2026-02-30',a,deny=True)
    privacy('hold','-',a,'missing',deny=True)
    assert privacy('status')['legal_holds'] == 0 and not store.get_memory(a)['pinned']
    assert privacy('suppress','2000-01-01',a,b) == {'processed':2}
    assert set(suppress.expired(store)) == {a,b}
    privacy('hold','2000-01-01',a,b)
    assert legal.report(store)['due_for_review'] == privacy('status')['due'] == 2
    privacy('unsuppress',a,deny=True)
    assert privacy('expire') == {'lifted':0}
    privacy('release',a,b)
    assert privacy('expire') == {'lifted':2}
    assert privacy('status')['suppressed'] == 0 and store.get_memory(a)['pinned']
    privacy('delete',a,deny=True)
    store.set_pinned(a,False)
    privacy('suppress','-',a)
    privacy('unsuppress',a)
    assert store.get_memory(a)['state']=='active'
    print('Atomic holds, review dates, held expiry, release and suppression PASS')

with fixture() as (store, db, c):
    receipt=module('redaction_receipt')
    policy=module('sensitive_policy')
    body='The lantern lease mentions [REDACTED AWS KEY] and [REDACTED API KEY].'
    a=add(store,body)
    for _ in range(2):
        assert privacy('redaction',a)=={'count':2}
    rows=receipt.for_subject(store,a)
    assert len(rows)==1 and rows[0].labels==('api key','aws key')
    assert rows[0].receipt_id==receipt._receipt_id(a,'api key,aws key')
    assert privacy('scrub',a)=={'removed':1}
    privacy('redaction',a)
    b=add(store,'The fictional lantern lease is due in March.')
    privacy('policy',b,'derive','finance',deny=True)
    for grant in ('-','legal'):
        result=privacy('policy',b,'derive',grant)
        want=policy.decide(store.get_memory(b)['content'],action='derive',consent={grant:True}).as_dict()
        assert policy.history(store)[0]['content_hash']==want.pop('content_hash')
        assert result==want
    c.execute("INSERT INTO memory_embeddings VALUES(?,'fixture',1,?,datetime('now'))",(a,bytes(4)))
    c.commit()
    plan=privacy('delete',a)
    assert plan['counts']['redaction_receipts']==plan['counts']['memory_embeddings']==1
    privacy('delete',a,'--confirm',b,plan['preview'],deny=True)
    privacy('hold','-',a)
    privacy('delete',a,'--confirm',a,plan['preview'],deny=True)
    privacy('release',a)
    store.set_pinned(a,False)
    plan=privacy('delete',a)
    c.execute("UPDATE memories SET updated_at='2001-01-01' WHERE id=?",(a,))
    c.commit()
    privacy('delete',a,'--confirm',a,plan['preview'],deny=True)
    plan=privacy('delete',a)
    assert privacy('delete',a,'--confirm',a,plan['preview'])['purged']==plan['counts']
    assert not store.get_memory(a) and store.get_memory(b)
    assert not receipt.for_subject(store,a)
    assert tuple(c.execute('select preview,content_hash from deletions').fetchone())==(None,hashlib.sha256(body.encode()).hexdigest())
    assert privacy('status')['deletions']==1
    print('Fixed-label receipts, policy audit, stale and held deletion denial, purged indexes PASS')

with fixture() as (store, db, c):
    def write(op, uid, text, *args, deny=False):
        return run('--write-db',db,op,uid,text,*args,deny=deny)
    for label, text in [('legal','The lantern lease is valid.'),('third_party_personal','My friend owns a lantern.')]:
        write('remember',label,text,deny=True)
        write('remember',label,text,'--consent','health',deny=True)
        write('remember',label,text,'--consent',label)
    write('remember-project','other:lamp','The lamp needs oil.')
    write('correct','other:lamp','An unrelated project.',deny=True)
    write('archive','other:lamp','manual',deny=True)
    a=add(store,'The brass lantern illuminates the tower.')
    b=add(store,'The copper lantern illuminates the workshop.')
    c.execute("UPDATE memories SET approval_state='operator_approved'")
    c.commit()
    def search():
        return {r['id'] for r in json.loads(run('--db',db,'search','lantern'))}
    assert {a,b} <= search()
    c.execute("UPDATE memories SET scope_json=? WHERE id=?",(json.dumps({'owner':'elsewhere','project':'hidden'}),a))
    c.execute("INSERT INTO memory_dependencies(memory_id,evidence_id,created_at) VALUES(?,?,datetime('now'))",(b,a))
    c.commit()
    assert not {a,b} & search()
    privacy('policy',a,'recall','-',deny=True)
    c.execute('DELETE FROM memory_dependencies')
    c.commit()
    assert b in search()
    assert privacy('pause')['paused']==1
    assert not search()
    write('remember','paused','The lantern is paused.',deny=True)
    assert privacy('resume')['paused']==0 and b in search()
    print('Consent isolation, owner/project, derived evidence and pause PASS')

with fixture() as (store, db, c):
    a=add(store,'The lantern uses a quartz prism.')
    with subprocess.Popen([binary,'--warm-counts',db], env=dict(HOME=str(db.parent),PATH=''),
                          stdin=-1,stdout=-1,text=True) as p:
        def cached(tick):
            p.stdin.write(json.dumps(dict(tick=tick,op='search',query='quartz'))+'\n')
            p.stdin.flush()
            return json.loads(p.stdout.readline())[0]
        assert cached(1)==cached(2)==1
        with c:
            c.execute("UPDATE memories SET scope_json=? WHERE id=?", (json.dumps({'project':'other'}),a))
        assert cached(3)==0
        privacy('delete',a,deny=True)
        with c:
            c.execute("UPDATE memories SET scope_json='{}' WHERE id=?", (a,))
        assert cached(4)==1
        plan=privacy('delete',a)
        privacy('delete',a,'--confirm',a,plan['preview'])
        assert cached(5)==0
        p.stdin.close()
        assert p.wait(timeout=5)==0
    print('Warm cache revoked on changed scope and confirmed deletion PASS')
