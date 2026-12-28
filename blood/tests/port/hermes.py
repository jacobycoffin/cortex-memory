"""Migration bridge only. Pinned Hermes plugin writes, native process reads."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'parity'))
from reader import ROOT, isolate


def offline(event, args):
    if event in ('socket.connect','socket.getaddrinfo','socket.sendto'):
        raise AssertionError('network attempted')


class Registry:
    def register_memory_provider(self, provider):
        assert provider.name == 'cortex'
        self.provider = provider

    def register_hook(self, name, hook):
        assert name == 'transform_llm_output' and callable(hook)


def recall(query, path, *, current=None):
    result = subprocess.run([ROOT/'cortex-bin','--provider','cortex',path,query],
                            env=dict(HOME=home,PATH=''),capture_output=True,text=True,
                            timeout=8,check=True)
    assert not result.stderr
    result = json.loads(result.stdout)
    if current is not None:
        assert all(e['content'] == current for e in result['evidence']), 'stale or foreign evidence'
        assert 'copper' not in json.dumps(result).lower(), 'obsolete text in provider response'
    return [r['id'] for r in result['rows']]


sys.addaudithook(offline)
with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    import _cortex_bench_src as ref
    ctx = Registry()
    ref.register(ctx)
    plugin = ctx.provider
    db = Path(home)/'shared.db'
    other = Path(home)/'other.db'
    Store(other).close()
    other.chmod(0o600)
    plugin._explicit_config.update(db_path=str(db),background_preload=False,
                                   semantic_fusion_weight=0,warm_embeddings=False,
                                   cross_session_continuity=False,memory_receipts=False)
    plugin.initialize('synthetic',hermes_home=home)
    try:
        db.chmod(0o600)
        store = plugin._store
        conn = store._conn
        assert Path(conn.execute('pragma database_list').fetchone()[2]) == db
        plugin.on_memory_write('add','user','I prefer copper lanterns in the cedar workshop.')
        (pid,), = conn.execute("select proposal_id from memory_creation_proposals where status='pending'")
        assert not recall('copper',db)
        store.review_memory_creation(pid,'remember')
        (uid,), = conn.execute("select id from memories where approval_state='operator_approved'")
        assert recall('copper',db) == [uid] and not recall('copper',other)
        store.add_memory('Copper shingles belong to the private project.',scope={'project':'private'},
                         source_type='benchmark',source_category='TOOL_VERIFIED',
                         approval_state='operator_approved',storage_policy='explicit')
        assert recall('copper',db) == [uid]
        assert not recall('private project',db)
        corrected = 'I prefer violet lanterns in the cedar workshop.'
        assert store.correct_memory(uid,corrected)
        assert len(store.versions(uid)) >= 2
    finally:
        plugin.shutdown()
    assert recall('violet',db,current=corrected) == [uid], 'corrected record missing'
    # Ranked recall may follow associations. Even on the original cue it must
    # never surface the old content or the other project's matching record.
    assert recall('copper',db,current=corrected) in ([],[uid])
    reopened = Store(db)
    try:
        assert reopened.set_state(uid,'archived')
    finally:
        reopened.close()
    assert not recall('violet',db) and not recall('workshop',db)
