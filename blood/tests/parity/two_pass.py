"""Exercise the oracle's callable interface using the pinned extractor, not a model."""
from dataclasses import asdict
import os
import sqlite3
import subprocess
import sys
from reader import Path, isolate, read, tempfile
from refusal import samples

with tempfile.TemporaryDirectory() as home:
    os.environ.pop('CORTEX_TWO_PASS',None)
    db = Path(home)/'passes.db'
    s = isolate(home)(db)
    db.chmod(0o600)
    from _cortex_bench_src import two_pass, extraction
    conn=s._conn
    before=conn.serialize()
    empty=read(db,'disagreements')
    assert conn.serialize()==before and empty==[two_pass.report(s)]
    turns=['','Short.','Twelve words? Is this one a sentence?',
           'I prefer amber paper. I prefer amber paper.',
           'The project requires a compass and the server runs on Tuesdays.',
           'Remember that the harbor closes at sunset.',
           'The fix was verified with a clean restart.',
           'This sentence contains generic prose! A question about a chart?',
           'The project uses a silver map; the project requires a chart.',
           'The server   uses the amber compass.\nThe lamp is blue.']
    for role in ('user','assistant'):
        def extract(text):
            return [fact.content for fact in extraction.extract_candidates(text,role=role)]
        for turn in turns:
            expected=two_pass.run(s,turn,accept=lambda candidate:bool(extract(candidate)),also_propose=extract)
            before=conn.serialize()
            actual, = read(db,'passes-'+role,turn)
            assert actual==asdict(expected),(actual,expected)
            assert before==conn.serialize()
    item=two_pass.queue(s)[0]
    assert two_pass.resolve(s,item['disagreement_id'],'ignore')
    report=two_pass.report(s)
    assert report['over_reach'] and report['missed'] and report['queued']==report['total']-1
    before=conn.serialize()
    assert read(db,'disagreements')==[report]
    other=Path(home)/'other.db'
    copy=sqlite3.connect(other)
    conn.backup(copy)
    copy.close()
    script=Path(os.environ['CORTEX_SRC'])/'scripts/two_pass.py'
    out=subprocess.check_output([sys.executable,'-B',script,'--db',other],text=True)
    assert out.splitlines()[0]==(f"{report['total']} disagreements recorded, {report['queued']} queued "
                                 f"({report['over_reach']} over-reach, {report['missed']} missed), enabled=False")
    for fragment in samples:
        read(db,'passes-user',turns[3]+' '+fragment,reject=True)
    assert before==conn.serialize()
    s.close()
    print('20 two-pass outcomes with the pinned deterministic extractor, report and CLI totals; no writes')
