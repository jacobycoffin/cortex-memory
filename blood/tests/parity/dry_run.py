"""Offline dry-run: compare both projections and rendered operator output."""
import dataclasses
import json
import os
import subprocess
import sys
from reader import isolate, read, tempfile, Path, ROOT
from refusal import samples

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'projection.db'
    store = isolate(home)(db)
    db.chmod(0o600)
    from _cortex_bench_src import dry_run
    body = 'The server runs on the harbor bridge every evening.'
    turns = [body, 'Nothing.', 'Remember that the harbor gate closes at sunset.',
             'The project uses the silver chart. Nothing.',
             'The fix was verified with a clean restart yesterday.',
             body+' The project requires sunlight.', 'I prefer green apples; I prefer green apples;',
             'I want you to run this today. My role is navigator.',
             'The project uses the ivory compass and the server runs on Tuesdays.',
             ' '.join('Note %d.' % i for i in range(10))]
    count = 0
    for populated in (False,True):
        if populated:
            mid,fresh = store.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',
                approval_state='operator_approved',storage_policy='explicit')
            assert fresh
        before = store._conn.serialize()
        for i,text in enumerate(turns):
            for source,role in [('USER_EXPLICIT','user'),('USER_IMPLICIT','user'),
                                ('USER_STATED','assistant'),('USER_CORRECTION','user')]:
                arg = json.dumps(dict(text=text,role=role,source=source))
                expected = dry_run.project(store,text,role=role,source_category=source)
                render = dry_run.render(expected)
                expected['items'] = [dataclasses.asdict(x) for x in expected['items']]
                got, = read(db,'dry-run',arg)
                assert got.pop('render') == render,(text,render,got)
                assert got == expected,(text,got,expected)
                if i==0 and role=='user':
                    assert got['counts']=={'duplicate' if populated else 'remember':1}
                if i in (0,2,5) and source=='USER_EXPLICIT':
                    script = Path(os.environ['CORTEX_SRC'])/'scripts/dry_run.py'
                    other = Path(home)/'other.db'
                    import sqlite3
                    with sqlite3.connect(other) as target:
                        store._conn.backup(target)
                    target.close()
                    actual = subprocess.check_output([sys.executable,'-B',script,'--db',other,text],text=True)
                    assert actual == render+'\nnothing was stored\n'
                count += 1
        assert store._conn.serialize()==before
    for fragment in samples:
        read(db,'dry-run',json.dumps(dict(text=body+' '+fragment,role='user',source='USER_EXPLICIT')),reject=True)
    for source in ('UNRECOGNIZED',''):
        read(db,'dry-run',json.dumps(dict(text=body,role='user',source=source)),reject=True)
    assert store._conn.serialize()==before
    store.close()
    print(count,'dry-run projections, six paired script bodies, credential refusal and unchanged database')
