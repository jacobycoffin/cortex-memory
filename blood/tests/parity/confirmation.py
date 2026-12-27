"""Read-only confirmation; never increment counters on a correction."""
from dataclasses import asdict
from reader import Path, tempfile, read, isolate

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'confirmation.db'
    s=isolate(tmp)(db)
    db.chmod(0o600)
    from _cortex_bench_src import confirmation
    body='The harbor signal lantern emits blue light every evening at sunset.'
    uid,fresh=s.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',
        approval_state='operator_approved',storage_policy='explicit')
    assert fresh
    c=s._conn
    before=c.serialize()
    cases=[body,body.upper(),body.replace('blue','green'),body.replace('every evening',''),
           body+' Includes rain and snow.', 'Unrelated stone bridge.', 'The harbor signal.',
           'The vault path section notes.', 'Blue light every evening at sunset']
    for contrast in ('actually it is','superseded','no longer','moved to','is now','instead of',
                     'changed from','was wrong','Correction','obsolete',"now it's"):
        cases.append(contrast+' '+body)
    reasons=set()
    for query in cases:
        result=confirmation.find_confirmation(s,query)
        got=read(db,'confirmation',query)
        assert got==([asdict(result)] if result else []),(query,got,result)
        reasons.add(result.reason if result else None)
    assert reasons=={None,'restated with high containment','near-verbatim restatement'}
    assert c.serialize()==before
    with c:
        c.execute("update memories set scope_json=json_object('channel','amber') where id=?",(uid,))
    assert not read(db,'confirmation',body)
    with c:
        c.execute("update memories set scope_json='{}' where id=?",(uid,))
        c.execute("update memory_recall_memberships set revoked_at='2025-01-01' where memory_id=?",(uid,))
    assert not read(db,'confirmation',body)
    s.close()
    print(len(cases),'paired restatements, corrections and misses; scope and revocation refused')
