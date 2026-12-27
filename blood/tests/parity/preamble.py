"""Global operator projection, not a channel-scoped prompt."""
from reader import isolate, add, read, tempfile, Path, json
with tempfile.TemporaryDirectory() as home:
    db=Path(home)/'synthetic.db'
    s=isolate(home)(db)
    db.chmod(0o600)
    from _cortex_bench_src import bootstrap_block, constraints
    c=s._conn
    def compare():
        for cap in [1,120,180,250,500,900]:
            target=bootstrap_block.build(s,budget=cap).as_dict()
            assert read(db,'preamble',str(cap))==target,cap
    compare()
    for i in range(8):
        text=f'Never close the gate {i} near the café. Check the lamp.' if i<4 else f'Garden {i} '+('small willow trees '*8).strip()
        uid=add(s,text)
        c.execute('update memories set pinned=1,importance=?,confidence=?,scope_json=? where id=?',
                  (i/10,1-i/10,json.dumps({'project':['amber','river'] if i%2 else 'river'}),uid))
        c.commit()
        constraints.promote(s,uid,text)
        compare()
    s.close()
    print('pinned clauses, project arrays, constraints and truncation passed')
