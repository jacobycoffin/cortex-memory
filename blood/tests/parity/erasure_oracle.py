"""Characterize reference erasure including non-FK recall material, synthetic only."""
from reader import Path, tempfile, isolate, add, read
from importlib import import_module
import json
import os

with tempfile.TemporaryDirectory() as tmp:
    os.environ['CORTEX_RTBF_SALT']='synthetic'
    store = isolate(tmp)(Path(tmp)/'erase.db')
    db=Path(tmp)/'erase.db'
    db.chmod(0o600)
    c=store._conn
    erase=import_module('_cortex_bench_src.rtbf')
    hold=import_module('_cortex_bench_src.legal_hold')
    subject='Linden Example'
    uid=add(store,subject+' uses the orange lantern.')
    other=add(store,'The copper umbrella is in the cupboard.')
    store.add_edge(uid,other,'relates_to',evidence_type='fixture')
    c.execute("INSERT INTO memory_embeddings VALUES(?, 'fixture',1,?,datetime('now'))",(uid,bytes(4)))
    c.commit()
    assert hold.place(store,[uid],reason='fixture').placed==[uid]
    try:
        erase.purge(store,subject,confirm=subject)
        raise AssertionError('purge bypassed hold')
    except erase.PurgeRefused:
        pass
    assert hold.release(store,uid)
    assert read(db,'fts','lantern')[0]['id']==uid
    receipt=erase.purge(store,subject,confirm=subject)
    assert receipt['matched']==1 and erase.fulfilled(store,subject)
    assert store.get_memory(other) and not store.get_memory(uid)
    counts={table:c.execute(f'SELECT count(*) FROM {table} WHERE memory_id=?',(uid,)).fetchone()[0]
            for table in ('memory_fts','memory_versions','memory_embeddings')}
    counts['raw_match']=c.execute("SELECT count(*) FROM memory_fts WHERE memory_fts MATCH 'lantern'").fetchone()[0]
    counts['joined_hits']=len(read(db,'fts','lantern'))
    # Explicitly test whether reusing an identifier can revive stale search terms.
    import subprocess
    result=subprocess.run(['./cortex-bin','--write-db',db,'remember',uid,'A fresh unrelated umbrella.'],capture_output=True)
    counts['reuse_exit']=result.returncode
    counts['revived_hits']=len(read(db,'fts','lantern'))
    assert counts == dict(memory_fts=1,memory_versions=0,memory_embeddings=1,raw_match=1,
                          joined_hits=0,reuse_exit=1,revived_hits=0),counts
    print(json.dumps(counts,sort_keys=True))
    store.close()
