"""Bounded, complete cohorts only. Do not disclose a blocked input or peer."""
from reader import read, isolate, Path, tempfile
import sqlite3
import os
import sys
import subprocess

with tempfile.TemporaryDirectory() as home:
    db=Path(home)/'confirm.db'
    s=isolate(home)(db)
    db.chmod(0o600)
    from _cortex_bench_src import confirmation
    conn=s._conn
    def check():
        before=conn.serialize()
        actual,=read(db,'confirmation-report')
        expected=confirmation.corroboration_stats(s)
        expected.update(verbatim=0,restated=0,corrections=0)
        for mid,body in conn.execute("SELECT id,content FROM memories WHERE state='active'"):
            if confirmation.is_correction(body):
                expected['corrections']+=1
                continue
            found=confirmation.find_confirmation(s,body,exclude_id=mid)
            if found:
                expected['verbatim' if found.verbatim else 'restated']+=1
        assert actual==expected,(actual,expected)
        copy=Path(home)/'script.db'
        target=sqlite3.connect(copy)
        conn.backup(target)
        target.close()
        script=Path(os.environ['CORTEX_SRC'])/'scripts/confirmation_report.py'
        lines=subprocess.check_output([sys.executable,'-B',script,'--db',copy,'--sample','0'],text=True).splitlines()
        total=actual['total']
        matched=actual['verbatim']+actual['restated']
        assert lines[0]==f'active memories: {total} ({total} tested)'
        assert lines[1]==(f"corroborated today: {actual['corroborated']}/{total} ({actual['corroborated']/max(total,1):.1%}) "
                          f"- confirmed {actual['confirmations']}, validated {actual['validations']}, helpful {actual['helpful']}")
        assert lines[2]==f'restatements found: {matched}/{total} ({matched/max(total,1):.1%})'
        assert lines[-1]==f"skipped as corrections: {actual['corrections']}"
        assert before==conn.serialize()
        return actual
    check()
    phrase='The harbor signal lantern emits blue light every evening at sunset.'
    for text in (phrase,phrase.replace('evening','evening outside'),phrase.replace('every evening',''),
                 'Correction: the harbor no longer uses lanterns.', 'The project uses a wooden compass.'):
        mid,created=s.add_memory(text,source_type='benchmark',source_category='TOOL_VERIFIED',
            approval_state='operator_approved',storage_policy='explicit')
        assert created
    s.log_access(mid,'confirmed',query='compass')
    actual=check()
    assert actual['verbatim'] and actual['restated'] and actual['corrections'] and actual['corroborated']
    with conn:
        conn.execute("UPDATE memories SET scope_json=json_object('channel','amber') WHERE id=?",(mid,))
    read(db,'confirmation-report',reject=True)
    with conn:
        conn.execute("UPDATE memories SET scope_json='{}' WHERE id=?",(mid,))
        conn.execute("UPDATE memory_recall_memberships SET revoked_at='2025-01-01' WHERE memory_id=?",(mid,))
    read(db,'confirmation-report',reject=True)
    s.close()
    print('Matched full-cohort script totals, own ID excluded, restricted/revoked cohorts refused')
