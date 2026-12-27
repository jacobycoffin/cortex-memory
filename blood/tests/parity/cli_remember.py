"""Paired public --db remember records, including duplicate pin and kind change."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json
import contextlib,io,sys
from unittest.mock import patch

with tempfile.TemporaryDirectory() as home:
    Store=isolate(home)
    from _cortex_bench_src import cli
    db=Path(home)/'native.db';oracle=Path(home)/'reference.db'
    s=Store(db);ref=Store(oracle);db.chmod(0o600)
    env=dict(PATH='',HOME=home)
    def run(*args):
        return json.loads(subprocess.check_output([ROOT/'cortex-bin','--db',db,*args],env=env,timeout=10))
    def snapshot(con,ids):
        for t in ('memories','memory_recall_memberships','memory_presentations','memory_versions','memory_write_decisions','memory_fts','memory_context_terms'):
            for row in con.execute('select * from '+t+' order by rowid'):
                obj=dict(row)
                for key,v in list(obj.items()):
                    if key in ('decision_id','recall_set_id','system_from','created_at','updated_at','observed_at'): del obj[key]
                    elif v in ids:obj[key]=ids.index(v)
                    elif key.endswith('_json'): obj[key]=json.loads(v)
                yield t,obj
    left=[];right=[]
    def check(*args):
        out=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory','--db',str(oracle),'remember',*args]),contextlib.redirect_stdout(out):
            assert cli.main()==0
        a=json.loads(out.getvalue());b=run('remember',*args)
        left.append(a.pop('memory_id'));right.append(b.pop('memory_id'))
        assert a==b
        def features(con,ids):
            return sorted((ids.index(mid),key,weight) for mid,key,weight in con.execute('SELECT memory_id,feature,weight FROM memory_features'))
        x,y=features(ref._conn,left),features(s._conn,right)
        assert x==y,(len(x),len(y),sorted(set(x)-set(y))[:3],sorted(set(y)-set(x))[:3])
        stats='SELECT feature,document_frequency FROM feature_stats ORDER BY feature'
        assert [tuple(x) for x in ref._conn.execute(stats)]==[tuple(x) for x in s._conn.execute(stats)]
        for (t,x),(u,y) in zip(snapshot(ref._conn,left),snapshot(s._conn,right),strict=True):
            assert t==u and x==y,(t,[(k,v,y.get(k)) for k,v in x.items() if v!=y.get(k)])
    text='The cedar workshop uses a violet lantern.'
    check(text);check('--pin',text);check(text,'--kind=preference')
    for kind in ['semantic','decision','preference','procedure','identity','prospective','operational']:
        check('--kind',kind,'The orchard has a quiet fountain near the '+kind+' pavilion.')
    assert len(set(right))==8
    check('   The CEDAR   workshop uses a violet lantern.  ')
    assert right[-1]==right[0] and left[-1]==left[0]
    for body in ('The Atlas server runs release-mode v2.1 with 3.5 GB of cache.',
                 'The Atlas delivery window begins at 12:30 UTC.',
                 'The Atlas lab uses build_id42 with OAK-19 and API.v1.',
                 'The Atlas project uses a blue canvas. The second build needs a green flag.'):
        check(body)
    for query in ('violet lantern','cedar workshop','absentquartz'):
        out=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory','--db',str(oracle),'search',query]),contextlib.redirect_stdout(out):
            assert cli.main()==0
        got=run('search',query)
        expected=json.loads(out.getvalue())
        for hit in expected: hit['id']=right[left.index(hit['id'])]
        assert got==expected,(query,got,expected)
    with s._conn:
        s._conn.execute("CREATE TRIGGER deny_refresh BEFORE INSERT ON memory_context_terms BEGIN SELECT RAISE(ABORT,'fixture'); END")
    before=s._conn.serialize()
    failed=subprocess.run([ROOT/'cortex-bin','--db',db,'remember',text],capture_output=True,env=env,timeout=10)
    assert failed.returncode!=0 and not failed.stdout and s._conn.serialize()==before
    with s._conn:s._conn.execute('DROP TRIGGER deny_refresh')
    s._conn.execute('delete from blood_direct_origin where mid=?',(right[0],));s._conn.commit()
    assert right[0] not in [x['id'] for x in run('search','violet lantern')]
    print('public CLI: normalized ledger plus features and frequencies, seven kinds, repeat posting rollback and provenance isolation passed')
