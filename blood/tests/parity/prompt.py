"""Operator compilation, never an authorization oracle for provider context."""
from reader import isolate, read, add, tempfile, Path

with tempfile.TemporaryDirectory() as home:
    db = Path(home) / 'prompt.db'
    store = isolate(home)(db)
    from _cortex_bench_src.prompt_compiler import compile_prompt
    db.chmod(0o600)
    conn = store._conn
    calls = 0

    def check(*args):
        global calls
        opts = dict(per_section=args[0], budget=args[1]) if args else {}
        expected = compile_prompt(store, **opts).as_dict()
        before = conn.execute('pragma data_version').fetchone()[0]
        for _ in range(2):
            actual = read(db, 'prompt', '', *args)
            assert actual == expected, (opts, actual, expected)
            calls += 1
        assert conn.execute('pragma data_version').fetchone()[0] == before
        return expected

    try:
        check()
        for i, kind in enumerate(['prospective','operational','preference','identity','decision'] * 4):
            uid = add(store, f'Synthetic harbor entry {i}')
            body = ['   Snow\nfall\tand\u0085rain\u3000海🪴 ', 'é'*158+'  xy', 'x'*160, 'y'*161, 'limit'][i%5]
            conn.execute("""UPDATE memories SET content=?,kind=?,pinned=?,source_category=?,
                state=?,valid_to=?,created_at='2026-01-01' WHERE id=?""",
                (body,kind,int(i%3==0),'USER_CORRECTION' if i%4==0 else 'TOOL_VERIFIED',
                 'archived' if i in (4,7) else 'active','2025-01-01' if i==6 else None,uid))
        conn.commit()
        check()
        for cap in [0,1,2,6,100]:
            full = check(cap,1000000)['chars']
            for budget in [0,1,200,700,full,full+1,full+2]:
                result = check(cap,budget)
                if cap and budget==0:
                    assert result['over_budget'] and result['dropped']
        read(db,'prompt','',101,1,reject=True)
        read(db,'prompt','','no',1,reject=True)
        print('Python exact prompt objects:',calls,'including Unicode, protected overflow and stable digests')
    finally:
        store.close()
