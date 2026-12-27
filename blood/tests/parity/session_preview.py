"""Preview only: no automatic boost and no new channel retention."""
from dataclasses import dataclass
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add, math

@dataclass(frozen=True)
class Hit:
    memory: dict
    score: float = 0.3
    components: dict | None = None

with tempfile.TemporaryDirectory() as home:
    path = Path(home)/'scope.db'
    store = isolate(home)(path)
    path.chmod(0o600)
    from _cortex_bench_src import session_scope as reference
    c = store._conn
    ids = [add(store, f'The violet workshop uses a {item}.') for item in ['lathe','drill','lamp','gauge']]
    def preview(q, channel='blue',session='work'):
        env = dict(PATH='', HOME=home, CORTEX_BLOOD_WRITES="yes", CORTEX_BLOOD_SESSION=session, CORTEX_BLOOD_CHANNEL=channel)
        data = json.dumps(dict(query=q, ids=ids))
        mark = c.execute('pragma data_version').fetchone()[0]
        raw = subprocess.check_output([ROOT/'cortex-bin','--batch',path,'session-preview',data],env=env,timeout=5)
        assert c.execute('pragma data_version').fetchone()[0] == mark
        return json.loads(raw)
    refused = subprocess.run([ROOT/'cortex-bin','--batch',path,'session-preview',json.dumps(dict(query='do that',ids=ids))],
                             env=dict(PATH='', HOME=home, CORTEX_BLOOD_SESSION='work', CORTEX_BLOOD_CHANNEL='blue'),capture_output=True,timeout=5)
    assert refused.returncode==1 and not refused.stdout
    assert not any(preview('do that')['bonuses'])
    with c:
        c.execute('alter table access_log add column blood_channel text')
        c.execute("update memories set approval_state='operator_approved'")
    def visit(i, channel='blue',session='work'):
        with c:
            c.execute("insert into access_log(memory_id,event,session_id,blood_channel,created_at) values(?,'retrieved',?,?,datetime('now',printf('+%d seconds',(select count(*) from access_log))))",(ids[i],session,channel))
    for i in [0,1,0,2]: visit(i)
    recent = reference.recent_memory_ids(store,'work')
    assert recent == [ids[2],ids[0],ids[1]]
    queries = ['do that','the same for CT116','go ahead','which one?','cortex roadmap','that violet brass lantern',
               'that violet lantern','another 35','go back now','the second one','previous','...','',"the drill's switch",'the other one']
    for q in queries:
        hits = [Hit(dict(id=i)) for i in ids]
        elliptical = reference.is_elliptical(q)
        changed,n = reference.apply_session_boost(hits,recent if elliptical else [])
        result = preview(q)
        assert result['elliptical']==elliptical, (q,result)
        assert sum(map(bool,result['bonuses']))==n
        assert all(math.isclose(a.score+b,expected.score) for a,b,expected in zip(hits,result['bonuses'],changed,strict=True))
    before = preview('do that')
    visit(3,'amber'); visit(3,'blue','other')
    assert preview('do that')==before
    assert not any(preview('do that','green')['bonuses'])
    visit(3)
    with c: c.execute('update memories set scope_json=? where id=?',(json.dumps(dict(channel='amber')),ids[3]))
    assert preview('do that')==before
    with c: c.execute('update memory_recall_memberships set revoked_at=created_at where memory_id=?',(ids[0],))
    assert preview('do that')['bonuses']==[0,0.03,0.06,0]
    store.close()
    print(len(queries),'paired elliptical decisions and session bonuses; audience and revocation controls passed')
