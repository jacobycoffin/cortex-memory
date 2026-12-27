"""Match write_dedup decisions; classifications route nonfacts before dedup."""
from reader import isolate, Path, add, read, tempfile
from refusal import samples
with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src import write_dedup,refinery
    db=Path(tmp)/'fiction.db'
    s=Store(db)
    db.chmod(0o600)
    text='The harbor lantern emits a blue signal at sunset.'
    add(s,text)
    add(s,'The tide chart lives near the pier.')
    actions=set()
    for line in [text,text.upper(),text[:-1]+' each evening.',text.replace('blue','red'),
                 'Fishermen carry wooden boxes.', 'The tide chart lives near the pier and dock.',
                 'The harbor lantern emits a blue signal.', '']:
        verdict=write_dedup.decide(s,line)
        actual=read(db,'preflight',line)
        actions.add(actual['action'])
        assert actual=={k:getattr(verdict,k) for k in actual},(line,actual,verdict)
    assert actions=={'reject','merge','insert'}
    for line in ['TBD','Placeholder','Tool execution observation: failed','Build completed.', 'Exit code: 1']:
        report=refinery.classify_record_role({'content':line})
        result=read(db,'preflight',line)
        assert result['action']=='reject' and result['reason'] in report['readability_flags']
    assert read(db,'preflight',text+samples[0])==dict(action='reject',reason='credential')
    s.close()
    print('insert, merge, reject, clarity flags and no credential echo passed')
