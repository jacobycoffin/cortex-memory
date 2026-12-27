"""Only invented text. Neither a client argument nor a different class grants access."""
from reader import Path, tempfile, isolate
from refusal import invoke, samples
from importlib import import_module
import os

with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    gate = import_module('_cortex_bench_src.consent_gate')
    hold = import_module('_cortex_bench_src.legal_hold')
    db = Path(tmp)/'consent.db'
    log = Path(tmp)/'events'
    os.environ.update(CORTEX_BLOOD_LOG=str(log),CORTEX_BLOOD_SCOPE='demo',CORTEX_BLOOD_WRITES='yes')
    store = Store(db)
    db.chmod(0o600)
    c = store._conn
    for i,text in enumerate(['A fictional bank statement.', 'My doctor likes kites.', 'My brother likes puzzles.']):
        uid='sample'+str(i)
        expected=gate.decide(text)
        assert expected.verdict=='ask'
        name=expected.class_name
        args=['--write-db',db,'remember',uid,text]
        for flags in [[],['--consent','technical'],['--consent',"other'"]]:
            assert invoke(*args,*flags,code=1)==''
        assert invoke(log,'remember','demo',uid,text,code=1)==''
        assert not log.exists()
        assert not c.execute('SELECT id FROM memories WHERE id=?',(uid,)).fetchone()
        assert invoke(*args,'--consent',name)=='OK\n'
        granted=gate.decide(text,consent={name:True})
        row=c.execute('SELECT content_hash,verdict,class,reason FROM consent_decisions WHERE memory_id=?',(uid,)).fetchone()
        assert tuple(row)==(granted.content_hash,granted.verdict,name,granted.reason)
    for text in ('The work laptop has an invoice.', 'My brother has a mortgage.'):
        assert invoke('--write-db',db,'correct',uid,text,'--consent','finance',code=1)==''
    assert invoke('--write-db',db,'correct',uid,'A bank '+samples[0],'--consent','finance',code=1)=='REFUSED\n'
    assert hold.place(store,[uid],reason='fixture').placed==[uid]
    change=['--write-db',db,'correct',uid,'My doctor likes puzzles.','--consent','health']
    assert invoke(*change,code=1)==''
    assert len(store.versions(uid))==1
    assert c.execute('SELECT count(*) FROM consent_decisions').fetchone()[0]==3
    store.set_pinned(uid,False)
    assert invoke(*change,code=1)==''  # hold independent of pin
    store.set_pinned(uid,True)
    assert hold.release(store,uid)
    assert invoke(*change,code=1)==''  # release does not clear pin
    store.set_pinned(uid,False)
    assert invoke(*change)=='OK\n'
    assert len(store.versions(uid))==2
    assert c.execute('SELECT count(*) FROM consent_decisions').fetchone()[0]==4
    store.close()
    print('Per-class receipts match Python, no cross-grant, hold and release, atomic rollback PASS')
