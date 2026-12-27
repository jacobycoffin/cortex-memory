"""Compare project inference and path-only strictness without granting scope."""
from reader import Path, tempfile, isolate, read, json
from itertools import product

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'fiction.db'
    s=isolate(tmp)(db)
    db.chmod(0o600)
    from _cortex_bench_src import project_detect as detect, project_scope as scope
    c=s._conn
    before=c.serialize()
    pool=['Orchid-iOS','orchid_ios','Amber Road','road','AB-12','...','Brass-Bells']
    count=0
    for content,query,cwd,messages in product(
            ['Orchid Orchid','plans/Orchid.md','src/Amber-Road/src.txt','plans/Orchid.md and notes/Brass.txt',
             'trial/railroad','private/Orchid/sub/path','path/Brass-Bells.md or home/Road','notes/AB-12.md'],
            ['','orchid','Orchid + Brass','railroad'],['','/src/Amber-Road'],[[],['Brass','orchid','Brass']]):
        payload=dict(content=content,query=query,cwd=cwd,messages=messages,candidates=pool)
        evidence=scope.infer_project(s,content,query=query,cwd=cwd,messages=messages,configured=pool)
        strict=scope.strict_project(s,content,configured=pool)
        expected=dict(project=evidence.project,scores=evidence.scores,strict=strict)
        result,=read(db,'project-preview',json.dumps(payload))
        assert result==expected,(payload,result,expected)
        count+=1
    assert read(db,'project-preview',json.dumps(dict(payload,candidates=[])))==[dict(project=None,strict=None,scores={})]
    assert before==c.serialize()
    read(db,'project-preview',json.dumps(dict(payload,candidates=['password='+'x'*32])),reject=True)
    s.close()
    print(count,'paired project score maps, ambiguity, alias, path fallback and strict previews passed')
