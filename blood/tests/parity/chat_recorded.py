"""Invented offline chat exchanges: no network, credentials, live data or activation.

These are synthetic fixtures, not provider captures. They exercise the pinned
Python default chat parser and decision paths with one admission candidate and
one pruning candidate. Native parser coverage lives in blood/chat_recorded.blood
and must bind to the exact same JSON bytes and digests.
"""
import copy
import json
import os
import socket
import sys
import tempfile
import uuid
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from reader import ROOT, isolate

ADMISSION_EXCHANGE = r'''{"fixture": "synthetic-chat-admission-v1", "endpoint": "http://127.0.0.1:9/v1/chat/completions", "request": {"model": "openai/gpt-4o-mini", "temperature": 0, "max_tokens": 1800, "messages": [{"role": "system", "content": "Synthetic recorded prompt. No provider was contacted."}, {"role": "user", "content": "{\"candidates\":[{\"proposal_id\":\"11111111-1111-4111-8111-111111111111\",\"content\":\"The fictional Alderport ferry carries a copper token on the winter route.\"}]}"}]}, "response": {"id": "synthetic-chat-admission-1", "model": "openai/gpt-4o-mini", "choices": [{"index": 0, "message": {"role": "assistant", "content": "{\"decisions\":[{\"proposal_id\":\"11111111-1111-4111-8111-111111111111\",\"action\":\"defer\",\"confidence\":0.42,\"reason\":\"Synthetic recorded defer for offline parser and decision coverage.\"}]}"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}, "candidate": {"proposal_id": "11111111-1111-4111-8111-111111111111", "content": "The fictional Alderport ferry carries a copper token on the winter route."}}'''
ADMISSION_SHA256 = '57afd8f84c0cd036c3d59e5357c81a19a65dc76221038cb799e3b5655c800141'

PRUNING_EXCHANGE = r'''{"fixture": "synthetic-chat-pruning-v1", "endpoint": "http://127.0.0.1:9/v1/chat/completions", "request": {"model": "openai/gpt-4o-mini", "temperature": 0, "max_tokens": 1800, "messages": [{"role": "system", "content": "Synthetic recorded prompt. No provider was contacted."}, {"role": "user", "content": "{\"policy_version\":\"adaptive_pruning_v1\",\"relevance_threshold\":0.25,\"candidates\":[{\"memory_id\":\"22222222-2222-4222-8222-222222222222\",\"content\":\"The fictional Cedarport ferry used a paper ticket for the 2003 winter route only.\"}]}"}]}, "response": {"id": "synthetic-chat-pruning-1", "model": "openai/gpt-4o-mini", "choices": [{"index": 0, "message": {"role": "assistant", "content": "{\"decisions\":[{\"memory_id\":\"22222222-2222-4222-8222-222222222222\",\"action\":\"keep\",\"confidence\":0.66,\"reason\":\"Synthetic recorded keep for offline parser and decision coverage.\"}]}"}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0}}, "candidate": {"memory_id": "22222222-2222-4222-8222-222222222222", "content": "The fictional Cedarport ferry used a paper ticket for the 2003 winter route only."}}'''
PRUNING_SHA256 = '6e0ae90ecf6e6cacdaedab19aaeae4cbd224b1f8fda10a46ae8ec830fe25c11f'


def offline(event, args):
    if event in ('socket.connect', 'socket.getaddrinfo', 'socket.sendto') or event == 'urllib.Request':
        raise AssertionError('network attempted')


sys.addaudithook(offline)


def load(raw, digest):
    assert sha256(raw.encode('utf-8')).hexdigest() == digest
    native_test = (ROOT / 'chat_recorded.blood').read_text()
    assert raw in native_test and digest in native_test, 'native test fixture drift'
    return json.loads(raw)


with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    from _cortex_bench_src import autojudge, cortex_records, relevance_pruning as pruning

    store_module = sys.modules[Store.__module__]
    admission = load(ADMISSION_EXCHANGE, ADMISSION_SHA256)
    pruning_exchange = load(PRUNING_EXCHANGE, PRUNING_SHA256)

    admission_id = admission['candidate']['proposal_id']
    admission_reason = 'Synthetic recorded defer for offline parser and decision coverage.'
    parsed_admission = autojudge._parse_decisions(admission['response'], {admission_id})
    assert parsed_admission == [{
        'proposal_id': admission_id,
        'action': 'defer',
        'confidence': 0.42,
        'reason': admission_reason,
    }], parsed_admission

    pruning_id = pruning_exchange['candidate']['memory_id']
    pruning_reason = 'Synthetic recorded keep for offline parser and decision coverage.'
    parsed_pruning = pruning._parse_pruning_decisions(
        pruning_exchange['response'], {pruning_id}
    )
    assert parsed_pruning == [{
        'memory_id': pruning_id,
        'action': 'keep',
        'confidence': 0.66,
        'reason': pruning_reason,
    }], parsed_pruning

    admission_store = Store(Path(home) / 'admission.db')
    admission_path = Path(home) / 'admission.db'
    admission_path.chmod(0o600)
    real_uuid4 = store_module.uuid.uuid4
    uuid_calls = {'count': 0}

    def deterministic_uuid4():
        uuid_calls['count'] += 1
        if uuid_calls['count'] == 1:
            return uuid.UUID(admission_id)
        return real_uuid4()

    with patch.object(store_module.uuid, 'uuid4', side_effect=deterministic_uuid4):
        proposal = admission_store.propose_memory_creation(
            admission['candidate']['content'],
            kind='semantic',
            source_type='conversation',
            source_category='AGENT_INFERENCE',
        )
    assert proposal['created'] and proposal['proposal_id'] == admission_id
    with admission_store.transaction() as conn:
        conn.execute(
            "UPDATE memory_creation_proposals SET first_seen_at=?, last_seen_at=? WHERE proposal_id=?",
            ('2000-01-01T00:00:00+00:00', '2000-01-01T00:00:00+00:00', admission_id),
        )

    admission_calls = []

    def replay_admission(url, key, payload, timeout):
        admission_calls.append((url, key, copy.deepcopy(payload), timeout))
        assert url == admission['endpoint'] and key == ''
        assert payload['model'] == admission['request']['model']
        assert payload['temperature'] == 0 and payload['max_tokens'] == 1800
        assert [message['role'] for message in payload['messages']] == ['system', 'user']
        body = json.loads(payload['messages'][1]['content'])
        candidate, = body['candidates']
        assert candidate['proposal_id'] == admission_id
        assert candidate['content'] == admission['candidate']['content']
        return copy.deepcopy(admission['response'])

    pruning_store = Store(Path(home) / 'pruning.db')
    pruning_path = Path(home) / 'pruning.db'
    pruning_path.chmod(0o600)
    with patch.object(cortex_records, 'uuid') as ids:
        ids.uuid4.return_value = pruning_id
        uid, created = pruning_store.add_memory(
            pruning_exchange['candidate']['content'],
            source_type='benchmark',
            source_category='TOOL_VERIFIED',
            storage_policy='explicit',
            importance=0.1,
            confidence=0.3,
        )
    assert created and uid == pruning_id
    with pruning_store._conn as conn:
        conn.execute(
            "UPDATE memories SET approval_state='operator_approved', "
            "created_at=datetime('now','-8000 days'), updated_at=datetime('now','-8000 days') WHERE id=?",
            (pruning_id,),
        )
    before_memory = tuple(
        pruning_store._conn.execute('SELECT * FROM memories WHERE id=?', (pruning_id,)).fetchone()
    )
    before_edges = pruning_store._conn.execute('SELECT count(*) FROM edges').fetchone()[0]

    pruning_calls = []

    def replay_pruning(url, key, payload, timeout):
        pruning_calls.append((url, key, copy.deepcopy(payload), timeout))
        assert url == pruning_exchange['endpoint'] and key == ''
        assert payload['model'] == pruning_exchange['request']['model']
        assert payload['temperature'] == 0 and payload['max_tokens'] == 1800
        assert payload['messages'][0]['content'] == pruning._SYSTEM_PROMPT
        body = json.loads(payload['messages'][1]['content'])
        assert body['policy_version'] == 'adaptive_pruning_v1'
        assert body['relevance_threshold'] == 0.25
        candidate, = body['candidates']
        assert candidate['memory_id'] == pruning_id
        assert candidate['content'] == pruning_exchange['candidate']['content']
        assert candidate['state'] == 'active' and candidate['relevance_score'] <= 0.25
        return copy.deepcopy(pruning_exchange['response'])

    clean_env = {
        'HOME': home, 'HERMES_HOME': home, 'CORTEX_HOME': home, 'CORTEX_DB': home + '/test.db',
        'CORTEX_SEMANTIC_WEIGHT': '0', 'CORTEX_PRELOAD': '0',
        'CORTEX_MODEL_DIR': home + '/missing', 'CORTEX_PYDEPS': home + '/missing',
        'CORTEX_LIVE_DISCOVERY': '0', 'PATH': os.defpath,
    }
    with patch.dict(os.environ, clean_env, clear=True), \
            patch.object(socket, 'socket', side_effect=AssertionError('network forbidden')):
        default_config = autojudge.AutoJudgeConfig.from_env()
        assert default_config.engine == 'chat' and default_config.link_engine == 'chat'
        assert default_config.model == admission['request']['model']

        config = autojudge.AutoJudgeConfig(
            enabled=True,
            endpoint=admission['endpoint'],
            api_key_env='SYNTHETIC_UNUSED',
        )
        report = autojudge.AutoJudge(config, provider_call=replay_admission).run(admission_store)
        assert len(admission_calls) == 1
        assert report['enabled'] is True and report['selected'] == 1
        assert report['applied'] == 0 and report['deferred'] == 1
        assert report['remembered'] == 0 and report['rejected'] == 0
        assert report['engine'] == 'chat' and report['link_engine'] == 'chat'
        assert report['model'] == admission['request']['model']
        assert report['usage'] == {'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0}
        assert admission_store._conn.execute(
            'SELECT count(*) FROM memories'
        ).fetchone()[0] == 0
        assert admission_store._conn.execute(
            'SELECT count(*) FROM operator_review_decisions'
        ).fetchone()[0] == 0
        status, last_seen = admission_store._conn.execute(
            'SELECT status, last_seen_at FROM memory_creation_proposals WHERE proposal_id=?',
            (admission_id,),
        ).fetchone()
        assert status == 'pending' and last_seen != '2000-01-01T00:00:00+00:00'

        pruning_config = autojudge.AutoJudgeConfig(
            enabled=True,
            endpoint=pruning_exchange['endpoint'],
            api_key_env='SYNTHETIC_UNUSED',
        )
        pruning_report = pruning.run_adaptive_pruning(
            pruning_store, pruning_config, provider_call=replay_pruning
        )
        assert len(pruning_calls) == 1
        assert pruning_report['enabled'] is True and pruning_report['mode'] == 'shadow'
        assert pruning_report['policy_version'] == 'adaptive_pruning_v1'
        assert pruning_report['selected'] == 1 and pruning_report['judged'] == 1
        assert pruning_report['applied'] == 0 and pruning_report['deferred'] == 0
        assert pruning_report['actions'] == {
            'archive': 0, 'cool': 0, 'keep': 1, 'orphan_strand': 0, 'quarantine': 0,
        }
        assert pruning_report['engine'] == 'chat'
        assert pruning_report['engine_used'] == 'chat'
        assert pruning_report['engine_note'] == ''
        assert pruning_report['engine_model'] == pruning_report['model'] == 'openai/gpt-4o-mini'
        assert pruning_report['usage'] == {
            'prompt_tokens': 0, 'completion_tokens': 0, 'total_tokens': 0,
        }
        run = pruning_store._conn.execute(
            "SELECT mode,status,model,relevance_threshold,candidate_count,"
            "judgment_count,applied_count,error,usage_json FROM adaptive_pruning_runs "
            "WHERE run_id=?",
            (pruning_report['run_id'],),
        ).fetchone()
        assert run['mode'] == 'shadow' and run['status'] == 'completed'
        assert run['model'] == 'openai/gpt-4o-mini' and run['relevance_threshold'] == 0.25
        assert (run['candidate_count'], run['judgment_count'], run['applied_count']) == (1, 1, 0)
        assert run['error'] is None
        assert json.loads(run['usage_json']) == {
            'completion_tokens': 0, 'prompt_tokens': 0, 'total_tokens': 0,
        }
        decision, = pruning_store._conn.execute(
            "SELECT action,confidence,reason,status,prior_state,applied_at "
            "FROM adaptive_pruning_decisions"
        ).fetchall()
        assert decision['action'] == 'keep' and decision['confidence'] == 0.66
        assert decision['status'] == 'proposed' and decision['prior_state'] == 'active'
        assert decision['applied_at'] is None
        assert decision['reason'] == (
            'Automatic LLM judgment (openai/gpt-4o-mini). ' + pruning_reason
        )
        assert before_memory == tuple(
            pruning_store._conn.execute('SELECT * FROM memories WHERE id=?', (pruning_id,)).fetchone()
        )
        assert before_edges == pruning_store._conn.execute('SELECT count(*) FROM edges').fetchone()[0]
        assert pruning_store._conn.execute('SELECT count(*) FROM memory_strands').fetchone()[0] == 0
        assert pruning_store._conn.execute('SELECT count(*) FROM pruning_regret').fetchone()[0] == 0

    admission_store.close()
    pruning_store.close()
    print('PASS synthetic recorded default chat parser and decisions: admission deferred, pruning keep proposed; no network or activation')
