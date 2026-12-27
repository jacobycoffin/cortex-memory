"""Replay actual script calls. Instrumentation means these are NOT timings."""
import contextlib,io,os,runpy,sqlite3,sys
from reader import ROOT,Path,read,isolate,tempfile

with tempfile.TemporaryDirectory() as tmp:
    isolate(tmp)
    scripts=Path(os.environ['CORTEX_SRC'])/'scripts'
    runpy.run_path(str(scripts/'benchmark_recall.py'))
    from cortex.retrieval import MemoryRetriever
    original=MemoryRetriever.search
    def run(script,options):
        db=Path(tmp)/(script+'.db')
        calls=[]
        details={}
        def capture(self,query,*args,**kwargs):
            if not calls:
                dest=sqlite3.connect(db)
                self.store._conn.backup(dest)
                dest.close()
                db.chmod(0o600)
            results=original(self,query,*args,**kwargs)
            details[query]=[(x.memory["source_ref"],x.score,x.estimated_tokens) for x in results]
            calls.append((query,kwargs['limit'],kwargs.get('token_budget',700),[x.memory['id'] for x in results]))
            return results
        argv=sys.argv
        try:
            MemoryRetriever.search=capture
            sys.argv=[script,*options]
            with contextlib.redirect_stdout(io.StringIO()) as log:
                try:runpy.run_path(str(scripts/(script+'.py')),run_name='__main__')
                except SystemExit as error:assert error.code in (0,1),error.code
        finally:
            MemoryRetriever.search=original
            sys.argv=argv
        assert log.getvalue() and calls
        ordered=membership=first=0
        for query,limit,budget,expected in calls:
            got=[row['id'] for row in read(db,'rank-seeds',query,limit,budget)]
            if got!=expected and ordered<2:
                with sqlite3.connect(db) as check:keys=dict(check.execute('SELECT id,source_ref FROM memories'))
                print(query,details[query],[(keys[x['id']],x['score'],x['cost']) for x in read(db,'rank-seeds',query,limit,budget)])
            ordered+=got!=expected
            membership+=set(got)!=set(expected)
            first+=got[:1]!=expected[:1]
        print(script,len(calls),'ordered/set/top1 differences',ordered,membership,first,flush=True)
        return len(calls),ordered,membership,first
    sample=run('benchmark_compare',['--sizes','32','--queries','16','--no-write'])
    assert sample==(17,0,0,0),sample
    full=run('benchmark',[])
    assert full==(200,0,0,0),full
