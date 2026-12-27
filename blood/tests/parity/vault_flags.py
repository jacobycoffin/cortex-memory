"""Compare paragraph splits, ordinal keys and explicit file caps on private notes."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src.vault import VaultIndexer
    root=Path(tmp)/'notes';root.mkdir()
    p=root/'Signals.md'
    text=' '.join(f'The workshop keeps a lamp at station {i}.' for i in range(24))
    p.write_text('# Signals\n'+text+'\n\nAnother long paragraph with spare glass lenses on the desk.\n# Signals\nAn extra light is placed in the loft above the kitchen.\n')
    (root/'Large.md').write_text('# Large\n'+text*13)
    import sys,contextlib,io
    from unittest.mock import patch
    from _cortex_bench_src import cli
    for cap in (-2,0,399,420,800,1700,8100):
        ref=Store(Path(tmp)/f'py{cap}.db')
        path=Path(tmp)/f'native{cap}.db';native=Store(path);path.chmod(0o600)
        oracle=VaultIndexer(ref,root,max_chars=cap,max_file_bytes=9000)
        def call(*extra):
            cmd=[ROOT/'cortex-bin','--db',path,'vault-index',f'--max-chars={cap}',root,'--max-file-bytes','9000',*extra]
            return json.loads(subprocess.check_output(cmd,env=dict(HOME=tmp,PATH=''),timeout=10))
        report={**oracle.plan()[1],'applied':False}
        for opts in [[f'--max-chars={cap}','--max-file-bytes','-2'],
                     ['--max-file-bytes=+9000','--max-chars','+800','--max-chars',str(cap)]]:
            args=['vault-index',str(root),*opts]
            out=io.StringIO()
            with patch.object(sys,'argv',['cortex-memory','--db',str(Path(tmp)/f'py{cap}.db'),*args]),contextlib.redirect_stdout(out):
                code=cli.main()
            before=native._conn.serialize()
            result=subprocess.run([ROOT/'cortex-bin','--db',path,*args],capture_output=True,env=dict(HOME=tmp,PATH=''),timeout=10)
            assert result.returncode==code==0,(args,result.returncode,code)
            assert json.loads(result.stdout)==json.loads(out.getvalue())==report
            assert before==native._conn.serialize()
        assert report==call(),(report,call())
        args=['vault-index',str(root),f'--max-chars={cap}','--max-file-bytes','9000','--apply']
        out=io.StringIO()
        with patch.object(sys,'argv',['cortex-memory','--db',str(Path(tmp)/f'py{cap}.db'),*args]),contextlib.redirect_stdout(out):
            assert cli.main()==0
        want=json.loads(out.getvalue());got=call('--apply')
        for obj in (want,got):
            for key in ('db_bytes','db_path'): obj['stats'].pop(key)
        assert want==got,[(k,v,got.get(k)) for k,v in want.items() if v!=got.get(k)]
        def chunks(s):
            return [tuple(row) for row in s._conn.execute('select chunk_key,ordinal,chunk_hash,content from document_chunks join memories on memory_id=id order by ordinal')]
        assert chunks(ref)==chunks(native)
        assert call()=={**oracle.plan()[1],'applied':False}
        # A changed cap does not rewrite a source whose file digest is intact.
        cap=500 if cap!=500 else 600
        oracle=VaultIndexer(ref,root,max_chars=cap,max_file_bytes=9000)
        assert call()=={**oracle.plan()[1],'applied':False}
        assert not call('--apply')['memories_updated']
        assert chunks(ref)==chunks(native)
        ref.close();native.close()
    print('vault flags, oversized file exclusion, seven chunk limits, repeated headings and no-op plans matched')
