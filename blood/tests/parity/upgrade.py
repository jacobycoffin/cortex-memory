"""Explicit upgrades of disposable historical shapes, not a production migrator."""
import sqlite3
from reader import add, isolate, Path, tempfile, read
from refusal import invoke
from schema import schema


def project(c):
    assert [r[0] for r in c.execute('pragma integrity_check')] == ['ok']
    assert not list(c.execute('pragma foreign_key_check'))
    return ([(k,n,' '.join(sql.split())) for k,n,sql in schema(c)],
            [tuple(r) for r in c.execute('select * from memories')],
            [tuple(r) for r in c.execute('select * from operator_review_decisions')],
            [tuple(r) for r in c.execute('select * from memory_features order by 1,2')],
            [tuple(r) for r in c.execute('select * from feature_stats order by 1')],
            [tuple(r) for r in c.execute('select * from memory_context_terms order by 1,2,3,4')],
            c.execute("select value from meta where key='schema_version'").fetchone()[0])


with tempfile.TemporaryDirectory() as tmp:
    Store = isolate(tmp)
    root = Path(tmp)
    oracle = root/'oracle.db'
    db = root/'copy.db'
    s = Store(oracle)
    add(s, 'The synthetic lantern uses a copper reflector.')
    s.close()
    def upgrade(code=0):
        assert invoke('--migrate',db,'apply','schema','--assume-copy',code=code) == ('' if code else 'OK\n')
    with sqlite3.connect(oracle) as c, sqlite3.connect(db) as n:
        db.chmod(0o600)
        c.executescript("""
            UPDATE meta SET value='33' WHERE key='schema_version';
            DROP INDEX idx_memory_features_feature;
            CREATE INDEX idx_memory_features_feature ON memory_features(feature);
            DELETE FROM memory_context_terms;
            DELETE FROM memory_features;
            DELETE FROM feature_stats;
            DROP INDEX idx_memories_role;
            ALTER TABLE memories DROP COLUMN origin_source_category;
            ALTER TABLE recall_runs DROP COLUMN rendered_tokens;
            DROP TABLE operator_review_decisions;
            CREATE TABLE operator_review_decisions(review_id TEXT PRIMARY KEY,item_type TEXT,item_key TEXT,
                proposal_id TEXT REFERENCES memory_creation_proposals(proposal_id),src_id TEXT,dst_id TEXT,
                action TEXT,reason_code TEXT,reason_text TEXT,prior_json TEXT,effect_json TEXT,
                learning_signal_json TEXT,actor TEXT,created_at TEXT,reversed_at TEXT);
            INSERT INTO operator_review_decisions VALUES('r','test','k',NULL,NULL,NULL,'accept','ok',NULL,
                '{}','{}','{}','tester','2025-01-01',NULL);
        """)
        c.backup(n)
        Store(oracle).close()
        assert invoke('--write-db',db,'remember','wrong','This must not land.',code=1)==''
        upgrade()
        assert project(c)==project(n), [set(x)^set(y) for x,y in zip(project(c),project(n)) if x!=y]
        upgrade()
        assert project(c)==project(n)
        assert read(db,'fts','lantern')
        with c:
            c.execute("update meta set value='33' where key='schema_version'")
            c.execute("update memories set context_mode='context_dependent',scope_json=json_object('channel','amber'),applicable_versions_json=json_array('v2')")
        c.backup(n)
        # The native copy has stale mode postings. Ask the oracle to derive
        # the correct terms independently from the same stored metadata.
        with c:
            c.execute('delete from memory_context_terms')
        Store(oracle).close()
        upgrade()
        assert project(c)==project(n)
        assert n.execute("select term_value from memory_context_terms where term_type='scope' and term_key='channel'").fetchone()==('amber',)
        assert n.execute('select context_mode,scope_json,applicable_versions_json from memories').fetchone()==('context_dependent','{"channel":"amber"}','["v2"]')
        # Unknown legacy modes must not turn channel-only rows into public rows.
        with c:
            c.execute("update meta set value='33' where key='schema_version'")
            c.execute("pragma ignore_check_constraints=on")
            c.execute("update memories set context_mode='legacy',scope_json=json_object('channel','amber'),applicable_versions_json=json_array('v2')")
        c.execute('pragma ignore_check_constraints=off')
        c.backup(n)
        before=n.serialize()
        Store(oracle).close()
        assert c.execute('select context_mode,scope_json,applicable_versions_json from memories').fetchone()==('standalone','{}','[]')
        upgrade(1)
        assert n.serialize()==before
        c.backup(n)
        n.executescript("""UPDATE meta SET value='33' WHERE key='schema_version';
            DROP INDEX idx_memories_role;
            CREATE TRIGGER stop BEFORE UPDATE ON meta BEGIN SELECT RAISE(ABORT,'fail'); END;""")
        before=project(n)
        upgrade(1)
        assert before==project(n)
        n.execute('DROP TRIGGER stop')
        for version in ('0','-1','35','34junk',''):
            n.execute("UPDATE meta SET value=? WHERE key='schema_version'",(version,))
            n.commit()
            # Python resets even unknown markers. Native intentionally refuses them.
            c.execute("UPDATE meta SET value=? WHERE key='schema_version'",(version,))
            c.commit()
            Store(oracle).close()
            assert project(c)[-1]=='34'
            before=project(n)
            upgrade(1)
            read(db,'fts','lantern',reject=True)
            assert before==project(n)
    print('Column, review FK, covering index, history preservation, repeat, rollback and version fences PASS')
