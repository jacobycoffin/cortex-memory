"""Synthetic-only operator round trips against pinned or local Python."""
from datetime import datetime, timedelta, timezone
import math
import os
import sys

from reader import Path, add, isolate, json, read, tempfile, ROOT, _cortex_modules
from refusal import invoke


def person():
    def replay(rows, project=1, task=1, day=100, turn=0, reject=False):
        arg = json.dumps([[7, project, task, day, turn], *rows])
        result = read(db, 'person-shadow', arg, reject=reject)
        if not reject:
            row, = result
            assert row['shadow']
            return row['basis'], row['value'], row['support_units']

    choices = [[7, 1, 1, i, 1, 100, 2, 2, 1] for i in range(1, 7)]
    echoes = [[7, 1, 1, i, 1, 100, 3+i%2, 2, 1] for i in range(7, 50)]
    assert replay(echoes + choices[:1]*20) == ('abstain', 0, 64)
    assert replay(choices + echoes) == ('tentative', 2, 384)
    assert replay(choices, day=130) == ('abstain', 0, 192)
    assert replay(choices, day=280) == ('abstain', 0, 0)
    assert replay(choices, project=2) == replay(choices, task=2) == ('abstain', 0, 0)
    assert replay([r[:-1]+[0] for r in choices]) == ('abstain', 0, 0)
    failed = [7, 1, 1, 6, 2, 100, 2, 2, 2]
    assert replay(choices + [failed, [7, 1, 1, 7, 1, 100, 2, 2, 1]]) == ('abstain', 0, 384)
    global_rule = [7, 0, 0, 50, 1, 90, 1, 1, 0]
    local = [7, 1, 1, 51, 2, 95, 1, 2, 0]
    history = choices + [global_rule, local]
    assert replay(history, project=2)[:2] == ('global', 1)
    assert replay(history, turn=1)[:2] == ('one_turn', 1)
    assert replay(history)[:2] == ('context', 2)
    assert replay(history+[[7, 1, 1, 51, 3, 100, 1, 1, 0]])[:2] == ('context', 1)
    assert replay(history+[[7, 1, 1, 51, 3, 100, 1, 0, 0]])[:2] == ('withdrawn', 0)
    for invalid in ([choices[0]]*129, [[8]+local[1:]], [local, local[:-2]+[1, 0]],
                    [local, [7, 2]+local[2:]], [[1]], [local], [[7,1,1,1,1,101,2,2,1]]):
        replay(invalid, project=0 if invalid == [local] else 1, reject=True)


def write(op, uid, value, reject=False):
    before = c.serialize()
    invoke('--write-db', db, op, uid, value, code=int(reject))
    if reject:
        assert c.serialize() == before, op


def operator():
    for key, text in zip('abcd', ['Always use concise build summaries.', 'Use detailed build summaries.',
                                 'The staging server runs on port 9001.', 'The monitor is green.']):
        write('remember', key, text)
    for i, body in enumerate(('The relay is not active.', 'The relay is not active?', 'Vault note: not active.',
                              'The monitor is blue. It is not off. Color is bright. Enable it.')):
        key = f'polarity-{i}'
        write('remember', key, body)
        write('record-polarity', key, 'manual')
        assert negative_facts.of(s, key) == negative_facts.classify(body)
    write('record-strength', 'a', 'manual')
    write('record-strength', 'a', 'manual')
    assert read(db, 'preference-summary')[0]['hard'] == 1
    assert c.execute('select signals from preference_strength').fetchone()[0].lower() == 'always'
    write('log-abstention', 'a', 'task:0.1:0.55')
    write('log-abstention', 'a', 'task:0.55:0.55')
    write('log-abstention', 'a', 'task:1.2:0.55', True)
    write('log-abstention', 'b', 'task:0.1:0.55', True)
    assert read(db, 'abstention-summary', '30') == [abstention_ledger.summary(s)]
    assert read(db, 'abstention-summary', '30')[0]['would_abstain'] == 0
    symlink = db.parent/'linked.db'
    symlink.symlink_to(db)
    invoke('--write-db', symlink, 'record-strength', 'b', 'manual', code=1)
    with c:
        c.execute("create table if not exists legal_holds(memory_id text, released_at text)")
        c.execute("insert into legal_holds(memory_id) values ('a')")
    write('dispute-open', 'a', 'b', True)
    write('dispute-open', 'b', 'a', True)
    write('self-correct', 'a', 'I meant the style is detailed.', True)
    with c:
        c.execute("update legal_holds set released_at='2026-01-01'")
    write('dispute-open', 'a', 'a', True)
    write('dispute-open', 'a', 'b')
    write('dispute-open', 'b', 'a')
    assert read(db, 'dispute-summary') == [dict(open=1, memories=2)]
    write('dispute-win', 'd', 'a', True)
    write('dispute-win', 'b', 'a')
    assert dispute.status(s, 'a') == 'superseded'
    assert c.execute("select supersedes_id from memories where id='b'").fetchone()[0] == 'a'
    write('dispute-undo', 'a', 'b', True)
    write('dispute-undo', 'b', 'a')
    write('dispute-close', 'a', 'b')
    assert read(db, 'dispute-summary')[0]['open'] == 0
    write('self-correct', 'c', 'Correction: The monitor is green.', True)
    write('self-correct', 'c', 'Actually I prefer concise reports.', True)
    text = 'Correction: The staging server runs on port 9002.'
    self_correction._ensure(s)
    with c:
        c.execute("create trigger fail_step before insert on self_corrections begin select raise(abort,'injected fault'); end")
    write('self-correct', 'c', text, True)
    with c:
        c.execute("drop trigger fail_step")
    write('self-correct', 'c', text)
    new, statement, marker = c.execute('select memory_id,statement,marker from self_corrections').fetchone()
    detected = self_correction.detect(text)
    assert (statement, marker) == (detected.statement, detected.marker)
    assert c.execute('select count(*) from belief_chain').fetchone()[0] == 2
    assert read(db, 'correction-history') == [self_correction.report(s)]
    assert c.execute("select state from memories where id='c'").fetchone()[0] == 'superseded'
    with c:
        c.execute('update memories set pinned=1 where id=?', (new,))
    write('undo-correction', 'c', new, True)
    with c:
        c.execute('update memories set pinned=0 where id=?', (new,))
    with c:
        c.execute("update memories set updated_at='2099' where id=?", (new,))
    write('undo-correction', 'c', new, True)
    with c:
        c.execute('update memories set updated_at=(select created_at from self_corrections) where id=?', (new,))
    write('undo-correction', 'c', new)
    write('undo-correction', 'c', new, True)
    assert tuple(c.execute("select state,content from memories where id='c'").fetchone()) == ('active', 'The staging server runs on port 9001.')
    assert read(db, 'correction-history') == [self_correction.report(s)]
    write('batch', 'atomic', json.dumps([['outcome', 'a', 't:failure'], ['outcome', 'missing', 't:failure']]), True)
    write('batch', 'atomic', json.dumps([['outcome', k, 't:success'] for k in 'ab']))
    assert read(db, 'outcome-report') == [outcomes.report(s)]


def reports():
    for i in range(25):
        uid = add(s, f'The spindle number is {i}.')
        if i < 20:
            s.log_access(uid, 'used')
        if i < 5:
            dispute.mark(s, uid, 'd')
            dispute.resolve(s, uid, 'd', winner='d')
    with c:
        c.execute('update memories set confidence=0.95')
    assert read(db, 'calibration-report') == [calibration.report(s)]
    assert any(k['overconfident'] for k in calibration.report(s)['kinds'])
    with c:
        c.execute("""insert into lifecycle_events(memory_id,from_state,to_state,reason,created_at)
                     values ('a','cold','active','test',datetime('now','-8 days'))""")
    for days in (7, 30):
        rev = read(db, 'regret-on', f'semantic:{days}')[0]
        assert rev['window_days'] == days and rev['all'] == regret.revivals(s, days=days)
    read(db, 'regret-on', 'semantic:0', reject=True)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    for key, seq in [('old', 'ssss'), ('new', 'sssss'), ('mixed', 'fffs')]:
        for i, grade in enumerate(seq):
            pc.record(s, key, 'success' if grade=='s' else 'failure',
                      at=now-timedelta(days=i+(181 if key=='old' else 0)))
    assert read(db, 'procedure-rank', now.isoformat()) == [r.as_dict() for r in pc.rank(s, now=now)]
    for i in range(10):
        candidates = [dict(memory_id=k, selected=k!='c', components=dict(lexical=i/5, graph=-1)) for k in 'abc']
        influence = [dict(memory_id=k, influenced=k=='a' and i%2==0) for k in 'bac'] if i<9 else []
        stamp = (now-timedelta(days=8 if i==8 else 0)).isoformat()
        with c:
            c.execute("""insert into memory_traces(trace_id,task_id,goal,context_summary,task_type,recall_mode,
                      retrieval_reason,candidate_memories_json,influence_json,created_at,updated_at)
                      values(?,?,'','',?,'','',?,?,?,?)""",
                      (str(i), str(i), 'build' if i<9 else 'empty', json.dumps(candidates), json.dumps(influence), stamp, stamp))
    before = c.serialize()
    row = dict(c.execute("select * from memories where id='a'").fetchone())
    measured = read(db, 'belief-stale', 'a')[0]
    assert math.isclose(measured['score'], trust_score.score(row, evidence=0, stale=True).score)
    slots = [['Station','port','USER_EXPLICIT','',0.5], ['station','port','DOCUMENT_EXTRACTED','',0.92],
             ['station','color','TOOL_VERIFIED','',0.8], ['','port','AGENT_INFERENCE','',0.98]]
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class Hit:
        memory: dict
        score: float
        components: dict

    hits = [Hit(dict(subject=a, predicate=b, source_category=d, source_type=e), f, {}) for a,b,d,e,f in slots]
    capped, count = source_authority.cap_conflicts(hits)
    preview = read(db, 'authority-shadow', json.dumps(slots))
    assert sum(item['capped'] for item in preview) == count == 1
    assert all(math.isclose(a['score'], b.score) for a,b in zip(preview, capped))
    read(db, 'authority-shadow', '[["test"]]', reject=True)
    actual, = read(db, 'weight-evidence')
    expected = s.scoring_weight_evidence()
    for report in (actual, expected):
        for item in report['task_types']:
            item['signals'].sort(key=lambda row: row['signal'])
    assert actual == expected, (actual, expected)
    for a,b,obj in [('The staging port is 9002.', 'Switch to 9002 now.', ''),
                    ('Use the SQL database.', 'Check storage.', ''),
                    ('The red spindle.', 'The red pulley.', ''),
                    ('The file is /var/test.csv', 'Open /var/test.csv now.', ''),
                    ('The station is green.', 'Bright blue', 'blue'), ('', 'unused', '')]:
        got, = read(db, 'influence-check', json.dumps([a,b,obj]))
        want = attribution.attribution_score(dict(content=a, object_value=obj), b)
        assert math.isclose(got, want, abs_tol=1e-9), (got, want)
    assert c.serialize() == before


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    if sys.argv[1:] == ['--main']:
        for name in list(sys.modules):
            if name.split('.')[0] == '_cortex_bench_src':
                del sys.modules[name]
        os.environ['CORTEX_SRC'] = str(ROOT.parent)
        Store = _cortex_modules()[0]
    from _cortex_bench_src import negative_facts, regret
    from _cortex_bench_src import trust_score, source_authority, abstention_ledger
    from _cortex_bench_src import attribution, calibration, dispute, outcomes, procedure_confidence as pc, self_correction
    db = Path(tmp)/'s.db'
    s = Store(db)
    db.chmod(0o600)
    c = s._conn
    assert read(db, 'calibration-report') == [calibration.report(s)]
    person()
    operator()
    reports()
    s.close()
    print('PASS synthetic preference replay, operator actions, calibration, procedure rank, attribution and signal evidence')
