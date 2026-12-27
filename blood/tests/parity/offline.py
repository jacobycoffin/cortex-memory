"""Ordered local replay, only temporary files. No profile or service."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json
import sqlite3

with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    from _cortex_bench_src import offline_queue as oracle
    root = Path(tmp)
    source, q, target, other = [root / name for name in ('ref.jsonl','q','target','other')]
    store = Store(root/'oracle.db')
    def run(*args, fail=False):
        p = subprocess.run([ROOT/'cortex-bin',*args],env={'HOME':tmp,'PATH':''},text=True,capture_output=True,timeout=10)
        assert p.returncode == int(fail), (args[:3],p.returncode,p.stderr)
        if not fail and p.stdout.strip() != 'OK': return json.loads(p.stdout)
    def queue(*a, **kw): return run('--queue',q,*a,**kw)
    def rendered():
        return subprocess.check_output([ROOT/'cortex-bin','--queue',q,'render'],env={'HOME':tmp,'PATH':''},text=True).splitlines()
    source.touch(mode=0o600)
    queue('init',target,'local')
    assert rendered()==oracle.render(source),(rendered(),oracle.render(source))
    items = ['The cedar workshop uses a violet lantern.', 'The blue harbor uses copper bells.', 'The nickel windmill has four wings.']
    for body in [items[0],items[0].replace(' ', '  '), *items[1:]]:
        assert queue('enqueue',body) == oracle.enqueue(source,content=body)
    assert queue('status')[0] == oracle.status(source)
    lock=sqlite3.connect(q)
    lock.execute('begin immediate')
    try:
        assert rendered()==oracle.render(source)
        assert queue('status')[0]==oracle.status(source)
    finally:
        lock.rollback();lock.close()
    queue('drain',target,fail=True)
    for path in (target,other): run('--init-db',path)
    queue('drain',other,fail=True)
    c = sqlite3.connect(target,isolation_level=None)
    c.execute("create trigger stop before insert on memories when new.content like '%harbor%' begin select raise(abort,'stop'); end")
    result = queue('drain',target)
    assert result['drained']==1 and result['remaining']==2 and result['stopped_on']
    assert queue('status')[0]['attempts']==1
    c.execute('drop trigger stop')
    assert queue('drain',target)['drained']==2
    assert oracle.drain(store,source)['drained']==3
    sql='select content,kind,state from memories order by rowid'
    assert list(c.execute(sql))==list(map(tuple,store._conn.execute(sql)))
    for text in items:
        assert queue('enqueue',text)==oracle.enqueue(source,content=text)
    assert queue('drain',target)==oracle.drain(store,source)
    assert c.execute('select count(*) from memory_versions').fetchone()==(3,)
    sample = 'sk'+'-'+'x'*32
    assert queue('enqueue','The synthetic key is '+sample)['reason']=='REFUSED'
    assert sample.encode() not in q.read_bytes()
    assert queue('status')[0]['entries']==0
    # A conflicting replay receipt must not drop the pending item or admit another.
    conflict=queue('enqueue',items[0])['key']
    c.execute("update blood_replays set digest='changed' where op=?",(conflict,))
    queue('enqueue','The amber lighthouse uses a prism.')
    result=queue('drain',target)
    assert result['remaining']==2 and result['parked']==1 and result['drained']==0
    assert '1 parked, 1 attempt(s)' in rendered()[0]
    assert c.execute('select count(*) from memories').fetchone()==(3,)
    q = root/'proposals'
    queue('init',other,'stage')
    key=queue('enqueue',items[0])['key']
    assert queue('drain',other)['drained']==1
    def recall(): return run('--provider','cortex',other,'Which workshop uses a violet lantern?')['evidence']
    assert not recall()
    run('--write-db',other,'review','offline-'+key,'remember')
    assert [x['content'] for x in recall()]==items[:1]
    run('--write-db',other,'review','offline-'+key,'undo')
    queue('enqueue',items[0])
    assert queue('drain',other)['drained']==0 and not recall()
    store.close()
    c.close()
    print('queue keys, order, failure/resume, destination binding, refusal, replay and provider approval/undo passed')
