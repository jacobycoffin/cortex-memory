"""Compare eligibility counts to an actual restore on an independent disposable store."""
from reader import add, read, isolate, Path, tempfile, json

with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    from _cortex_bench_src import core_backup as core
    db = Path(tmp)/'target.db'
    s = Store(db)
    db.chmod(0o600)
    c = s._conn
    text = ['The north telescope uses a copper lens.', 'The south telescope uses a steel lens.']
    a,b = [add(s,body) for body in text]
    with c:
        c.execute("update memories set approval_state='operator_approved'")
    def plan(entries, reject=False):
        raw=json.dumps(dict(format_version=1,entries=entries))
        before=c.serialize()
        rows=read(db,'core-restore-plan',raw,reject=reject)
        assert c.serialize()==before
        if not reject:
            result,=rows
            return result
    def compare(entries,index):
        copy=Store(Path(tmp)/f'oracle{index}.db')
        c.backup(copy._conn)
        result=core.restore(copy,'```json\n'+json.dumps(dict(format_version=1,entries=entries))+'\n```')
        assert not result.skipped
        pinned=copy._conn.execute('select count(*) from memories where pinned=1').fetchone()[0]
        expected=dict(matched=len(result.restored),missing=len(result.missing),would_pin=pinned)
        assert plan(entries)==expected,expected
        copy.close()
    one=dict(id=a,content=text[0],pinned=True)
    two=dict(id=b,content=text[1])
    missing=dict(id='elsewhere',content='The western telescope has a gold lens.',pinned=True)
    for i,entries in enumerate([[],[one],[one,one],[two,one],[missing],[one,missing,two],
            [dict(one,id=a[:8])],[dict(one,id='other-store',content='  THE   NORTH telescope uses a copper lens. ')]]):
        compare(entries,i)
    # Round trip the two actual exports and their Markdown-only bodies.
    for doc in (core.export(s).text,read(db,'core-export')[0]['text']):
        assert read(db,'core-restore-plan',doc)==[dict(matched=0,missing=0,would_pin=0)]
    s.set_pinned(a,True)
    exported=core.export(s).text
    native,=read(db,'core-export')
    s.set_pinned(a,False)
    assert core.parse(exported)[0]['pinned']
    before=c.serialize()
    for index,doc in enumerate((exported,native['text'],exported.split('```')[0],
            f'- [{a[:8]}] {text[0]} [fixture]\n- [{b[:8]}] {text[1]}',
            f'- [{b[:8]}] {text[1]}\n- [unknown] {missing["content"]}')):
        copy=Store(Path(tmp)/f'roundtrip{index}.db')
        c.backup(copy._conn)
        result=core.restore(copy,doc)
        assert result.restored and not result.skipped
        expected=dict(matched=len(result.restored),missing=len(result.missing),
                      would_pin=copy._conn.execute('select count(*) from memories where pinned=1').fetchone()[0])
        assert read(db,'core-restore-plan',doc)==[expected]
        copy.close()
    ambiguous=f'- [{a[:8]}] {text[0]} [x]y]'
    assert core.parse(ambiguous)[0]['content']==text[0]+' [x]y]'
    read(db,'core-restore-plan',ambiguous,reject=True)
    for bad in (exported.replace('north','west',1),exported+exported,
                exported.replace('Human-readable','- [hidden]'),exported.replace(a[:8],'bad-id',1),
                exported.replace('entries: 1 of 1','entries: 1 of 2'),
                exported.split('```')[0]+'```json\n{}\n```',exported.rstrip()[:-1],
                exported.replace('entries: 1','entries: 3'),'- [broken', '- [abc] '+text[0]+'\nnot a record'):
        read(db,'core-restore-plan',bad,reject=True)
    assert c.serialize()==before
    stale=dict(one,content=text[1])
    copy=Store(Path(tmp)/'stale.db')
    c.backup(copy._conn)
    assert core.restore(copy,'```json\n'+json.dumps(dict(entries=[stale]))+'\n```').restored==[a]
    assert copy.get_memory(a)['pinned'] and not copy.get_memory(b)['pinned']
    copy.close()
    absent=dict(matched=0,missing=1,would_pin=0)
    assert plan([stale])==absent
    for raw in ['{}','not-json','{"format_version":2,"entries":[]}',
                '{"format_version":1,"entries":[{"id":"a","id":"b","content":"test"}]}']:
        read(db,'core-restore-plan',raw,reject=True)
    for bad in [dict(one,pinned='false'),dict(one,id=None),dict(one,content='api_key='+'b'*40),dict(one,content='')]:
        plan([bad],True)
    for field,value,reset in [('scope_json','{"channel":"private"}','{}'),('approval_state','unreviewed','operator_approved'),('protected',1,0),('state','cold','active')]:
        with c: c.execute(f'update memories set {field}=? where id=?',(value,a))
        assert plan([one])==absent and plan([dict(one,id='elsewhere')])==absent
        with c: c.execute(f'update memories set {field}=? where id=?',(reset,a))
    with c: c.execute("update memory_recall_memberships set revoked_at=datetime('now') where memory_id=?",(a,))
    assert plan([one])==absent
    assert read(db,'core-restore-plan',exported)==[absent]
    assert read(db,'core-restore-plan',exported.split('```')[0])==[absent]
    s.close()
    print('8 payload and 5 document restore comparisons; stale ID, restricted members and malformed payloads withheld; no native pins')
