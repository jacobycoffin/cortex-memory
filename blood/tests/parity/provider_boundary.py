"""Characterize the pinned provider, never a live profile or a network."""
import os
import sys
from reader import add, isolate, read, Path, tempfile


def offline(event,args):
    if event in ('socket.connect','socket.getaddrinfo','socket.sendto'):
        raise AssertionError('unexpected network access')


sys.addaudithook(offline)
with tempfile.TemporaryDirectory() as home:
    src = os.environ['CORTEX_SRC']
    os.environ.clear()
    os.environ.update(CORTEX_SRC=src,PATH=os.defpath,TMPDIR=home)
    isolate(home)
    from _cortex_bench_src.hermes_provider import CortexMemoryProvider
    db = Path(home)/'fixture.db'
    for enabled in (False,True):
        p = CortexMemoryProvider(dict(db_path=str(db),memory_receipts=False,
            background_preload=False,semantic_fusion_weight=0,cross_session_continuity=enabled))
        p.initialize('fresh-blue',hermes_home=home,system_state={'namespace':'blue'})
        try:
            db.chmod(0o600)
            c = p._store._conn
            assert Path(c.execute('pragma database_list').fetchone()[2]).resolve()==db
            assert p._fleet is None and p._system_state=={'namespace':'blue'}
            if not enabled:
                one = add(p._store,'Shared harbor map')
                two = add(p._store,'Amber telescope notes')
                c.execute('update memories set scope_json=? where id=?',('{"namespace":"amber"}',two))
                c.execute("insert into access_log(memory_id,session_id,created_at,query,event) values(?,'last-amber',datetime('now','-1 minute'),'Amber observatory', 'used')",(two,))
                c.commit()
            floor = read(db,'floor','["blue"]')
            assert 'Amber' not in floor and 'Shared harbor map' in floor
            prior = read(db,'continuity','fresh-blue')
            assert prior['first_turn']
            output = p.prefetch('hello',session_id='fresh-blue')
            assert floor in output
            assert ('Amber telescope notes' in output)==enabled
            assert ('Amber observatory' in output)==enabled
            if enabled:
                assert prior['text'] in output
            print('Python provider: continuity',enabled,'other-channel body and query present:',enabled)
        finally:
            p._store.close()
