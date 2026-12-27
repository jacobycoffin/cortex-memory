"""No repository discovery, private fixtures or swapped model calls."""
from lifecycle import fixture,json
from reader import Path,read
import os,runpy

with fixture() as (s,db,c):
    scripts=Path(os.environ['CORTEX_SRC'])/'scripts'
    public=runpy.run_path(str(scripts/'check_repository.py'))
    root=db.parent/'sample'
    public['check_public_files'].__globals__['ROOT']=root
    compare=runpy.run_path(str(scripts/'model_swap_drill.py'))['compare']
    before=c.serialize()
    cases=[('tests/example'+suffix,'') for suffix in public['PRIVATE_PATH_SUFFIXES']]
    cases.extend(('docs/'+name,'test') for name in public['PRIVATE_FILENAMES'])
    for path in ('tests/a','benchmarks/b','docs/c','fixtures/d'):
        cases.extend([(path,'derived from the ' + 'private operator corpus'),(path,'taken from a synthetic example')])
    cases.extend(('example.txt',body) for body in ('/Users/'+'Example/example','/root/'+'.hermes/test','BEGIN '+'PRIVATE KEY',
        'sk-'+'A'*25,'ghp_'+'a'*21,'AKIA'+'Z'*16,'xoxb-'+'7'*22,'eyJ'+'a'*20+'.'+'b'*10+'.'+'c'*10))
    for path,body in cases:
        file=root/path
        file.parent.mkdir(parents=True,exist_ok=True)
        file.write_text(body)
        expected=not public['check_public_files']([file])
        assert read(db,'public-file-check',json.dumps([path,body]))==[expected],path
    for path,body in [('../bad',''),('/bad',''),('test','a\0b')]:
        read(db,'public-file-check',json.dumps([path,body]),reject=True)
    metrics=('hit_at_k','mean_recall_at_k','mrr')
    for step in (0,1e-10,1e-9,1.1e-9,.5):
        for count in range(4):
            pair=[{},dict.fromkeys(metrics[:count],step)]
            held,problems=compare(*pair)
            got=read(db,'swap-metrics',json.dumps(pair))
            assert held==(not got) and got==[x.split(':')[0] for x in problems]
    for bad in ('[]','[{},null]','[{}, {"mrr":true}]','[{"mrr":1e999},{}]'):
        read(db,'swap-metrics',bad,reject=True)
    assert before==c.serialize()
    print(len(cases),'public path/content comparisons; 20 metric comparisons, no swap or release')
