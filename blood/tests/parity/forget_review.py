"""Reviewed, reversible operator forget with version checks."""
from lifecycle import fixture, call, module, json

with fixture() as (s,db,c):
    a,b,d = [s.add_memory(f'The {term} bridge uses marker number {i}.',source_type='benchmark',
             source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')[0]
             for i,term in enumerate(('amber','amber','blue'))]
    with c:
        c.execute("update memories set observed_at='2020-05-03T12:00:00+00:00'")
    preview, = call(db,'forget-period','2020-05')
    assert preview['ids']==sorted([a,b,d]),preview
    assert preview['envelope']==module('forget_preview').envelope_for(preview['ids'],'range:2020-05',preview['created_at'])
    found,=call(db,'forget-entity','amber')
    assert set(found['ids'])=={a,b}
    def apply(*ids, reject=True):
        return call(db,'forget-apply',json.dumps(dict(envelope=found['envelope'],ids=ids)),reject=reject)
    apply(a,d)
    apply(a,a)
    with c:
        c.execute("update memories set protected=1 where id=?",(b,))
    apply(a,b)
    with c:
        c.execute("update memories set protected=0, content_hash='updated' where id=?",(b,))
    apply(a,b)
    assert not c.execute('select * from lifecycle_events').fetchall()
    assert apply(a,reject=False)==[dict(forgotten=[a])]
    apply(b)
    assert c.execute('select state from memories where id=?',(a,)).fetchone()[0]=='tombstoned'
    assert c.execute('select item_count from prune_receipts').fetchone()[0]==1
    assert a not in [r['memory_id'] for r in call(db,'replay-schedule')[0]['entries']]
    call(db,'restore',a)
    assert [row[0] for row in c.execute('select state from memory_versions where memory_id=? order by version_id',(a,))]==['active','tombstoned','active']
    with c:
        c.execute("update forget_previews set created_at='2020-01-01'")
    call(db,'forget-apply',json.dumps(preview),reject=True)
    print('PASS: period and entity envelope, stale, expired, duplicate and protected refusals, receipt and restore')
