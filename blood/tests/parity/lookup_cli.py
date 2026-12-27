"""Explicit CLI lookup never changes default or graph authority."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json
import contextlib, io, sys
from unittest.mock import patch

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'lookup.db'
    store = isolate(home)(db)
    from _cortex_bench_src import cli
    db.chmod(0o600)
    ids = [store.add_memory('The cedar workshop uses a '+noun+'.', source_type='benchmark',
            source_category='TOOL_VERIFIED', approval_state='operator_approved', storage_policy='explicit')[0]
           for noun in ('violet lantern','ceramic roof','bronze hinge','silver door')]
    con = store._conn
    with con:
        con.executemany("update memories set state='archived' where id=?", [(ids[1],),(ids[3],)])
        con.executemany("update memory_recall_memberships set eligibility='evidence_only' where memory_id=?", [(ids[2],),(ids[3],)])
    def compare(mask):
        flags = [f for i,f in enumerate(['--include-archived','--evidence-lookup']) if mask & (1<<i)]
        args = ['--db',str(db),'search','cedar workshop',*flags]
        out = io.StringIO()
        with patch.object(sys,'argv',['cortex-memory',*args]), contextlib.redirect_stdout(out):
            assert cli.main()==0
        ref = json.loads(out.getvalue())
        assert {ids.index(r['id']) for r in ref} == {i for i in range(4) if i & mask == i}
        p = subprocess.run([ROOT/'cortex-bin',*args],capture_output=True,text=True,timeout=10,
                           env=dict(PATH='',HOME=home,CORTEX_BLOOD_TRACE='stderr'))
        assert not p.returncode,(flags,p.stderr)
        got = json.loads(p.stdout)
        assert all(a['state']==b['state'] and a['content']==b['content'] for a,b in zip(ref,got,strict=True))
        assert [r['id'] for r in got]==[r['id'] for r in ref], flags
        for a,b in zip(ref,got,strict=True):
            assert abs(a['score']-b['score'])<0.00002,(flags,ids.index(a['id']),a['score'],b['score'],a['components']['graph'],b['components']['graph'])
        assert json.loads(p.stderr)['surface']=='cli' and not any(x in p.stderr for x in ids+['cedar','workshop'])
    for mask in (0,1,2,3,0): compare(mask)
    assert store.add_edge(ids[0],ids[2],'related',evidence_type='manual',explanation='Synthetic edge')
    compare(3)
    for opts in ([],['--include-archived'],['--evidence-lookup'],['--as-of=2020-05-03']):
        for limits in (['--limit=0'],['--limit','-1'],['--limit=+2','--limit=-5']):
            args=['--db',str(db),'search','cedar workshop',*opts,*limits]
            out=io.StringIO()
            with patch.object(sys,'argv',['cortex-memory',*args]), contextlib.redirect_stdout(out):
                assert cli.main()==0
            before=con.execute('pragma data_version').fetchone()[0]
            p=subprocess.run([ROOT/'cortex-bin',*args],capture_output=True,text=True,timeout=10,
                             env=dict(PATH='',HOME=home,CORTEX_BLOOD_TRACE='stderr'))
            assert p.returncode==0,(args,p.returncode)
            assert json.loads(out.getvalue())==json.loads(p.stdout)==[]
            assert json.loads(p.stderr)['candidates']==[] and 'cedar' not in p.stderr
            assert before==con.execute('pragma data_version').fetchone()[0]
    def restricted(*extra):
        args = ['--db',db,'search','--include-archived','--evidence-lookup','cedar workshop',*extra]
        got = json.loads(subprocess.check_output([ROOT/'cortex-bin',*args],env=dict(PATH='',HOME=home),timeout=10))
        assert [row['id'] for row in got]==[ids[0]],got
    with con:
        con.execute("update memories set valid_from='2010-01-01'")
        con.execute("update memories set scope_json=? where id=?",(json.dumps({'channel':'private'}),ids[1]))
        con.execute("update memory_recall_memberships set revoked_at='2020-01-01' where memory_id=?",(ids[2],))
        con.execute("update memories set approval_state='unreviewed' where id=?",(ids[3],))
    restricted()
    restricted('--as-of','2020-05-03')
    store.close()
print('CLI evidence and archive matrix matched')
