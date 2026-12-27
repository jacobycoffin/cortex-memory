"""Inspect pinned CLI serialization before its credential check. No model or HTTP calls.

Print only the synthetic request (no answer). Never substitute this for a recording.
"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tests/parity'))
from reader import isolate, read


def capture(home):
    Store = isolate(home)
    from _cortex_bench_src import cli, cortex_records, relevance_pruning as pruning
    from _cortex_bench_src.autojudge import AutoJudgeError
    raw = (ROOT / 'tests/parity/fixtures/jev-birchport/exchange.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest() == '51b237e6919ddd644c8c64e4379c6ae07cac28ea48f92ab55d7515188df47996'
    supplied = json.loads(raw)['candidate']
    memory = supplied['memory']
    db = Path(home) / 'selector.db'
    store = Store(db)
    db.chmod(0o600)
    with patch.object(cortex_records, 'uuid') as ids:
        ids.uuid4.return_value = memory['id']
        uid, created = store.add_memory(memory['content'], source_type='benchmark',
            source_category='TOOL_VERIFIED', storage_policy='explicit',
            importance=memory['importance'], confidence=0.3)
    assert created and uid == memory['id']
    with store._conn as conn:
        conn.execute("""UPDATE memories SET approval_state='operator_approved',
            created_at=datetime('now','-8000 days'),updated_at=datetime('now','-8000 days')""")
    payloads = []
    dumps = json.dumps

    def observe(value, *args, **kwargs):
        encoded = dumps(value, *args, **kwargs)
        if isinstance(value, dict) and set(value) == {'model', 'messages', 'temperature', 'max_tokens'}:
            payloads.append(json.loads(encoded))
        return encoded

    env = dict(HOME=home, HERMES_HOME=home, CORTEX_HOME=home, PATH='',
               CORTEX_LIVE_DISCOVERY='0', CORTEX_AUTO_JUDGE_ENABLED='1', CORTEX_SEMANTIC_WEIGHT='0')
    argv = ['cortex', '--db', str(db), 'auto-judge', '--prune']
    with patch.dict(os.environ, env, clear=True), patch.object(sys, 'argv', argv), \
            patch.object(socket, 'socket', side_effect=AssertionError('no sockets')), \
            patch.object(pruning, '_post_chat', side_effect=AssertionError('no chat')), \
            patch.object(pruning.jev, 'judge_pruning_candidate', side_effect=AssertionError('no Jev')), \
            patch.object(json, 'dumps', observe), contextlib.redirect_stdout(io.StringIO()) as out:
        try:
            cli.main()
        except AutoJudgeError as exc:
            assert 'credential' in str(exc)
        else:
            raise AssertionError('missing offline refusal')
    assert not out.getvalue()
    payload, = payloads
    system, user = payload['messages']
    assert system == {'role': 'system', 'content': pruning._SYSTEM_PROMPT}
    body = json.loads(user['content'])
    assert body['policy_version'] == pruning.ADAPTIVE_PRUNING_POLICY_VERSION
    candidate, = body['candidates']
    assert candidate['content'] == memory['content'] and candidate['memory_id'] == uid
    assert candidate['score_evidence'] != supplied['score_evidence']
    assert candidate['relevance_score'] != supplied['relevance_score']
    before = conn.serialize()
    preview, = read(db, 'pruning-preview', '1')
    assert preview == {k: v for k, v in candidate.items() if k != 'content'}, (preview, candidate)
    assert before == conn.serialize()
    row, = conn.execute('select status,candidate_count,judgment_count,applied_count from adaptive_pruning_runs')
    assert tuple(row) == ('failed', 1, 0, 0)
    assert conn.execute('select count(*) from adaptive_pruning_decisions').fetchone()[0] == 0
    store.close()
    return payload


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as home:
        encoded = json.dumps(capture(home), indent=2) + '\n'
        assert encoded.encode() == Path(__file__).with_name('pruning-request-only.json').read_bytes()
        sys.stdout.write(encoded)
