"""Differential reversible lifecycle checks on disposable v34 stores only."""
from reader import Path, tempfile, isolate, add, ROOT, subprocess, json
import importlib
from contextlib import contextmanager


def module(name):
    return importlib.import_module('_cortex_bench_src.' + name)


def call(db, op, *args, reject=False):
    r = subprocess.run([ROOT/'cortex-bin', '--lifecycle', db, op, *args],
                       capture_output=True, timeout=10, env={'HOME': str(db.parent), 'PATH': ''})
    assert not r.stderr and r.returncode == int(reject), (op, r.returncode)
    if reject:
        assert not r.stdout
    else:
        return json.loads(r.stdout)


@contextmanager
def fixture():
    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp)/'synthetic.db'
        store = isolate(tmp)(db)
        db.chmod(0o600)
        try:
            yield store, db, store._conn
            assert not store._conn.execute('pragma foreign_key_check').fetchall()
            assert store._conn.execute('pragma integrity_check').fetchone()[0] == 'ok'
        finally:
            store.close()


def ladder():
    with fixture() as (s, db, c):
        ids = [add(s, f'The fictional observatory keeps sample number {i} in drawer {i}.') for i in range(9)]
        c.execute("update memories set created_at='2000-01-01T00:00:00+00:00', kind='episode'")
        c.execute("update memories set last_used_at=datetime('now','-20 days'),retrieved_count=12 where id=?", (ids[1],))
        # Exercise fractional day formatting regardless of the test host's UTC hour.
        for uid, hours in [(ids[7], 6), (ids[8], 18)]:
            c.execute("update memories set created_at=datetime('now','-800 days',?) where id=?",
                      (f'-{hours} hours',uid))
        c.execute("update memories set last_helpful_at=datetime('now') where id=?", (ids[2],))
        c.execute("update memories set kind='procedure' where id=?", (ids[3],))
        c.execute('update memories set pinned=1 where id=?', (ids[4],))
        c.execute("update memories set kind='semantic' where id=?", (ids[5],))
        c.commit()
        assert module('legal_hold').place(s, [ids[6]], reason='fixture').placed
        c.execute('update memories set pinned=0 where id=?', (ids[6],))
        c.commit()
        def plan():
            expected = module('forget_ladder').plan(s)
            assert not expected.protection_failures
            before = c.execute('pragma data_version').fetchone()[0]
            rows = call(db, 'plan')
            assert before == c.execute('pragma data_version').fetchone()[0]
            assert {r['memory_id']: r['reason'] for r in rows} == {
                x.memory_id: 'forget ladder: '+x.reason for x in expected.steps}, ([x.reason for x in expected.steps], [r['reason'] for r in rows])
            return rows
        original = plan()
        assert {x['memory_id'] for x in original} == set(ids) - set(ids[2:5]+[ids[6]])
        c.execute("create trigger abort_event before insert on lifecycle_events begin select raise(abort,'stop'); end")
        call(db, 'walk', reject=True)
        assert plan() == original and not c.execute('select 1 from memory_versions where system_to is not null').fetchall()
        c.execute('drop trigger abort_event')
        for target in ('cold','archived','tombstoned'):
            expected = plan()
            assert call(db, 'walk') == expected
            assert s.get_memory(ids[0])['state'] == target
            assert s.get_memory(ids[6])['state'] == 'active'
            actual = c.execute('select ids_json from prune_receipts order by rowid desc').fetchone()[0]
            assert json.loads(actual) == [r['memory_id'] for r in expected]
        assert plan() == []
        call(db, 'suppress', ids[6], reject=True)
        for i in (1, 2):
            call(db, 'restore', ids[0])
            assert module('restore_ladder').restore_count(s, ids[0]) == i
            assert bool(s.get_memory(ids[0])['pinned']) == (i == 2)
            assert len(call(db, 'walk')) == 2-i
        assert s.get_memory(ids[0])['state'] == 'active'
        assert call(db, 'walk') == []
        call(db, 'suppress', ids[0])
        assert module('suppression').is_suppressed(s, ids[0])
        call(db, 'unsuppress', ids[0])
        assert not module('suppression').is_suppressed(s, ids[0])
        assert not c.execute('select * from suppressions').fetchall()
        call(db, 'restore', 'absent', reject=True)
        call(db, 'delete', ids[0], reject=True)
        print('ladder: oracle plans, rollback, hold, receipts, second restore pin, suppression passed')


def clusters():
    with fixture() as (s, db, c):
        ids = [add(s, 'The observatory stores the blue telescope inside the northern cabinet'+suffix)
               for suffix in ('.', ' upstairs.', ' downstairs.', ' elsewhere.', ' today.')]
        c.execute('update memories set pinned=1 where id=?', (ids[0],))
        c.execute("update memories set scope_json=? where id=?", ('{"channel":"amber"}', ids[3]))
        c.execute('update memories set protected=1 where id=?', (ids[4],))
        c.commit()
        def states():
            return [tuple(r) for r in c.execute('select id,state,pinned,protected,content from memories order by id')]
        initial = states()
        expected = s.consolidate(dry_run=True)
        assert expected['member_count'] == 2, expected
        shadow, = call(db, 'shadow')
        assert shadow == dict(expected, run_id=shadow['run_id']), (expected, shadow)
        assert states() == initial
        call(db, 'undo', shadow['run_id'], reject=True)
        c.execute("create trigger stop before insert on lifecycle_events begin select raise(abort,'stop'); end")
        call(db, 'consolidate', reject=True)
        assert states() == initial and not c.execute('select * from consolidation_runs where not dry_run').fetchall()
        assert not c.execute("select * from edges where relation='consolidates'").fetchall()
        c.execute('drop trigger stop')
        applied, = call(db, 'consolidate')
        rid = applied['run_id']
        assert applied == dict(expected, run_id=rid, dry_run=False)
        changed = states()
        assert {r[0] for r in changed if r[1]=='cold'} == set(ids[1:3])
        assert c.execute("select count(*) from edge_evidence where source_ref=?", ('consolidation:'+rid,)).fetchone()[0] == 2
        assert call(db, 'undo', rid) == [{'run_id':rid,'restored':2}]
        assert states() == initial
        assert call(db, 'undo', rid)[0]['restored'] == 0
        assert c.execute("select count(*) from lifecycle_events where reason like 'undo consolidation %'").fetchone()[0] == 2
        py = s.consolidate(dry_run=False)
        assert states() == changed
        assert s.undo_consolidation(py['run_id'])['restored'] == 2 and states() == initial
        print('consolidation: matched shadow, applied members, audit, atomic failure and idempotent undo')


def thresholds():
    import contextlib, io, sys
    from unittest.mock import patch
    with fixture() as (store, db, con):
        cli = module('cli')
        ids = [add(store, 'The observatory stores the blue telescope inside the northern cabinet '+suffix)
               for suffix in ('upstairs.', 'downstairs.')]
        with con:
            con.execute('update memories set pinned=1 where id=?', (ids[0],))
        def state():
            return [tuple(r) for r in con.execute('select id,state,pinned from memories order by id')]
        initial = state()
        for opts, count in [(['--threshold=1'], 0), (['--threshold', '0.78'], 1),
                            (['--threshold', '1', '--threshold', '0.78'], 1),
                            (['--apply', '--threshold=1'], 0), (['--threshold=0.78', '--apply'], 1)]:
            args = ['--db', str(db), 'consolidate', *opts]
            out = io.StringIO()
            with patch.object(sys, 'argv', ['cortex-memory', *args]), contextlib.redirect_stdout(out):
                assert cli.main() == 0
            ref = json.loads(out.getvalue())
            assert ref['member_count'] == count
            expected = state()
            if expected != initial:
                summary=io.StringIO()
                with patch.object(sys,'argv',['cortex-memory','--db',str(db),'undo-consolidation',ref['run_id']]),contextlib.redirect_stdout(summary):
                    assert cli.main()==0
                assert json.loads(summary.getvalue())==dict(run_id=ref['run_id'],restored=count)
            assert state() == initial
            got = json.loads(subprocess.check_output([ROOT/'cortex-bin', *args], timeout=10,
                             env={'PATH':'', 'HOME':str(db.parent)}))
            assert got == dict(ref, run_id=got['run_id']), (ref, got)
            assert state() == expected
            if expected != initial:
                reply=json.loads(subprocess.check_output([ROOT/'cortex-bin','--db',db,'undo-consolidation',got['run_id']],timeout=10,env={'HOME':str(db.parent),'PATH':''}))
                assert reply==dict(json.loads(summary.getvalue()),run_id=got['run_id'])
                assert state() == initial
        print('CLI consolidation: matched cutoffs, repeated options, preview, apply and undo')


if __name__ == '__main__':
    ladder()
    clusters()
    thresholds()
