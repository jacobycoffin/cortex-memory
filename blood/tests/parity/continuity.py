"""Diagnostic only: show why continuity.build is not channel authorization."""
from reader import isolate, add, read, Path, tempfile

with tempfile.TemporaryDirectory() as home:
    db = Path(home)/'session.db'
    s = isolate(home)(db)
    from _cortex_bench_src.continuity import build, first_turn
    db.chmod(0o600)
    c = s._conn
    cases = 0

    def check(current):
        global cases
        expected = dict(first_turn=first_turn(s,current), text=build(s,current_session=current))
        before = c.execute('pragma data_version').fetchone()[0]
        result = read(db,'continuity',current)
        assert result == expected,(result,expected)
        assert before == c.execute('pragma data_version').fetchone()[0]
        cases += 1
        return result

    def access(uid,session,minutes,query,event='used'):
        c.execute("insert into access_log(memory_id,session_id,created_at,query,event) values(?,?,datetime('now',?),?,?)",
                  (uid,session,f'-{minutes} minutes',query,event))
        c.commit()

    try:
        assert not check('new')['text']
        one = add(s,'Shared harbor map')
        two = add(s,'Amber telescope notes')
        access(one,'old',6000,'Old session beyond window')
        assert not check('new')['text']
        access(one,'current',1,'Current subject')
        assert not check('current')['first_turn']
        assert check('new')['first_turn']
        for i,q in enumerate(['How should the pier-lights work?', 'How should the pier-lights work?',
                              'yes', 'café harbor’s red_door?', 'Alder '+('long '*21),
                              'Older subject','outside query limit']):
            access(one,'before',i+4,q,'retrieved')
        check('current')
        c.execute("insert into prospective_items(memory_id,status,created_at,updated_at) values(?,'open','2026','2026')",(one,))
        c.execute('update memories set scope_json=? where id=?',('{"namespace":"amber"}',two))
        c.commit()
        access(two,'before',2,None)
        assert 'Amber telescope' in check('current')['text']
        assert 'Amber telescope' not in read(db,'floor','["blue"]')
        access(one,'before',3,'')
        c.execute('update memories set content=? where id=?',('A\n\tB '+'海'*140,one))
        c.commit()
        check('current')
        check('before')
        check("x' OR 1=1 --")
        check('')
        print('Continuity and first-turn comparisons:',cases,'unscoped prior session reproduced; not provider-safe')
    finally:
        s.close()
