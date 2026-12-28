"""Automatic post-commit BGE vectors after native review approval (synthetic only)."""
import json
import os
import sqlite3
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
BINARY = ROOT / 'cortex-bin'
MODEL = os.environ['CORTEX_BLOOD_MODEL']
ORT = os.environ['CORTEX_ORT_LIB']

OBSERVATORY = 'The observatory uses a brass astrolabe.'
WORKSHOP = 'The workshop door opens on Tuesday.'
LANTERN = 'The violet lantern hangs above the pier.'
ORCHARD = 'The red orchard grows pears in winter.'
TRAIL = 'The south trail uses granite markers.'


def run(env, *args, code=0, stdin=None):
    p = subprocess.run([str(BINARY), *map(str, args)], env=env, input=stdin,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == code, (args, p.returncode, p.stdout, p.stderr)
    assert p.stderr == '', (args, p.stderr)
    return p


def sql(db, statement, params=()):
    conn = sqlite3.connect(db)
    try:
        rows = conn.execute(statement, params).fetchall()
        conn.commit()
        return rows
    finally:
        conn.close()


def snapshot(db, text):
    return [(m[0], m[1], m[2]) for m in sql(db, 'select approval_state,state,content from memories where content=? order by id', (text,))]


def vectors(db):
    return sql(db, 'select memory_id,model_id,dim,vector from memory_embeddings order by memory_id')


def assert_vector(db, memory_id, text, env):
    expected = json.loads(run(env, '--embed', text).stdout)
    rows = sql(db, 'select model_id,dim,vector from memory_embeddings where memory_id=?', (memory_id,))
    assert len(rows) == 1, (memory_id, rows)
    model_id, dim, blob = rows[0]
    assert model_id == 'BAAI/bge-small-en-v1.5' and dim == 384 and len(blob) == 384 * 4
    actual = struct.unpack('<384f', blob)
    assert max(abs(a - b) for a, b in zip(actual, expected)) < 1e-4


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp)
    base = dict(PATH='', HOME=tmp, HERMES_HOME=tmp, CORTEX_HOME=tmp,
                OPENBLAS_NUM_THREADS='1')
    both = dict(base, CORTEX_BLOOD_MODEL=MODEL, CORTEX_ORT_LIB=ORT)
    # HERMES_HOME discovery alone must not enable automatic review embedding.
    (home / 'models').mkdir()
    (home / 'models' / 'bge-small-en-v1.5').symlink_to(Path(MODEL).resolve(), target_is_directory=True)

    def new_db(name):
        db = home / name
        p = run({'PATH': '', 'HOME': tmp}, '--init-db', db)
        assert p.stdout == 'OK\n'
        assert db.stat().st_mode & 0o777 == 0o600
        return db

    def stage(db, uid, text):
        p = run(base, '--write-db', db, 'stage', uid, text)
        assert p.stdout == 'OK\n'

    def approve(db, env, uid):
        p = run(env, '--db', db, 'review', 'approve', uid)
        rows = json.loads(p.stdout)
        assert len(rows) == 1 and rows[0]['proposal_id'] == uid
        assert rows[0]['action'] == 'remember' and rows[0]['memory_id']
        assert snapshot(db, sql(db, 'select content from memory_creation_proposals where proposal_id=?', (uid,))[0][0]) == [
            ('operator_approved', 'active', sql(db, 'select content from memory_creation_proposals where proposal_id=?', (uid,))[0][0])]
        return rows[0]['memory_id']

    def reject(db, env, uid):
        p = run(env, '--db', db, 'review', 'reject', uid)
        rows = json.loads(p.stdout)
        assert len(rows) == 1 and rows[0]['proposal_id'] == uid
        assert rows[0]['action'] == 'reject' and rows[0]['memory_id'] is None

    # Configured paths: only the newly approved eligible IDs are embedded.
    db = new_db('approved.db')
    for uid, text in [('north', OBSERVATORY), ('nook', WORKSHOP), ('west', LANTERN),
                      ('east', ORCHARD), ('south', TRAIL)]:
        stage(db, uid, text)
    north = approve(db, both, 'north')
    assert_vector(db, north, OBSERVATORY, both)
    sql(db, 'delete from memory_embeddings where memory_id=?', (north,))
    nook = approve(db, both, 'nook')
    assert_vector(db, nook, WORKSHOP, both)
    assert sql(db, 'select count(*) from memory_embeddings where memory_id=?', (north,)) == [(0,)]
    reject(db, both, 'west')
    assert sql(db, 'select count(*) from memories where content=?', (LANTERN,)) == [(0,)]
    before = run(both, '--db', db, 'review', 'preview-approve', 'east', 'south')
    token = json.loads(before.stdout)[0]['confirmation']
    assert len(vectors(db)) == 1
    confirm = run(both, '--db', db, 'review', 'confirm-approve', token, 'east', 'south')
    rows = json.loads(confirm.stdout)
    assert [row['proposal_id'] for row in rows] == ['east', 'south']
    assert all(row['action'] == 'remember' and row['memory_id'] for row in rows)
    assert_vector(db, rows[0]['memory_id'], ORCHARD, both)
    assert_vector(db, rows[1]['memory_id'], TRAIL, both)
    assert sql(db, 'select count(*) from memory_embeddings where memory_id=?', (north,)) == [(0,)]
    assert len(vectors(db)) == 3

    # Missing or invalid operator model paths: approval commits unchanged.
    db = new_db('unconfigured.db')
    for uid, text in [('north', OBSERVATORY), ('nook', WORKSHOP), ('west', LANTERN), ('east', ORCHARD)]:
        stage(db, uid, text)
    cases = [
        ({**base, 'CORTEX_ORT_LIB': ORT}, 'north'),
        ({**base, 'CORTEX_BLOOD_MODEL': MODEL}, 'nook'),
        ({**base, 'CORTEX_BLOOD_MODEL': str(home / 'missing-model'), 'CORTEX_ORT_LIB': ORT}, 'west'),
        ({**base, 'CORTEX_BLOOD_MODEL': MODEL, 'CORTEX_ORT_LIB': str(home / 'missing-ort.so')}, 'east'),
    ]
    for env, uid in cases:
        approve(db, env, uid)
    assert vectors(db) == []
    assert sql(db, "select count(*) from operator_review_decisions where item_type='creation'") == [(4,)]
    assert sql(db, 'select count(*) from memories') == [(4,)]

    # Best effort: paused provider, failed insert and ineligible row never roll
    # back or alter the committed approval, and a later eligible approval works.
    db = new_db('failure.db')
    for uid, text in [('north', OBSERVATORY), ('nook', WORKSHOP), ('west', LANTERN), ('east', ORCHARD)]:
        stage(db, uid, text)
    sql(db, "insert or replace into meta(key,value) values('provider_recall_paused','1')")
    paused = approve(db, both, 'north')
    assert vectors(db) == []
    sql(db, "delete from meta where key='provider_recall_paused'")
    sql(db, "create trigger block_vectors before insert on memory_embeddings begin select raise(abort,'blocked'); end")
    blocked = approve(db, both, 'nook')
    assert vectors(db) == []
    sql(db, 'drop trigger block_vectors')
    assert sql(db, 'pragma integrity_check') == [('ok',)]
    sql(db, "create trigger restrict_approved after update of status on memory_creation_proposals when new.proposal_id='west' and new.status='remembered' begin update memories set scope_json='{\"channel\":\"restricted\"}' where id=new.result_memory_id; end")
    restricted = approve(db, both, 'west')
    assert vectors(db) == []
    sql(db, 'drop trigger restrict_approved')
    assert sql(db, 'select scope_json from memories where id=?', (restricted,)) == [('{"channel":"restricted"}',)]
    later = approve(db, both, 'east')
    assert_vector(db, later, ORCHARD, both)
    assert [row[0] for row in vectors(db)] == [later]
    for memory_id in (paused, blocked, restricted, later):
        assert sql(db, 'select approval_state,state from memories where id=?', (memory_id,)) == [('operator_approved', 'active')]

    # Other native review approval surfaces use the same post-commit hook.
    db = new_db('writer.db')
    stage(db, 'north', OBSERVATORY)
    p = run(both, '--write-db', db, 'review', 'north', 'remember')
    assert p.stdout == 'OK\n'
    writer_id = sql(db, "select result_memory_id from memory_creation_proposals where proposal_id='north'")[0][0]
    assert_vector(db, writer_id, OBSERVATORY, both)

    db = new_db('client.db')
    stage(db, 'nook', WORKSHOP)
    client_env = dict(both, CORTEX_BLOOD_WRITES='yes', CORTEX_BLOOD_REVIEW='yes', CORTEX_BLOOD_SESSION='synthetic')
    p = run(client_env, '--client-v1', db, 'review', stdin=json.dumps({'id': 'nook', 'action': 'approve'}))
    assert json.loads(p.stdout) == {'version': 1, 'ok': True, 'result': True}
    client_id = sql(db, "select result_memory_id from memory_creation_proposals where proposal_id='nook'")[0][0]
    assert_vector(db, client_id, WORKSHOP, both)

    print('approval embedding: configured, new-only, missing-env, pause, failed insert,'
          ' eligibility fence, batch, writer and client-v1 passed')
