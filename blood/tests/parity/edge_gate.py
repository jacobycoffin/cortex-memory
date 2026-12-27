"""New contradictions score only after independent evidence or release."""
from datetime import datetime, timedelta, timezone
from lifecycle import fixture, module, json, subprocess
from reader import ROOT, _cortex_modules, read, Path
from contextlib import ExitStack
import select
import sys
import os
import sqlite3

with fixture() as (s,db,c), ExitStack() as stack:
    eq=module('edge_quarantine')
    def add(body):
        return s.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',
              approval_state='operator_approved',storage_policy='explicit')[0]
    left=add('The orange harbor signal is a bright amber lantern.')
    right=add('The orange harbor signal is a yellow flag.')
    reader=stack.enter_context(subprocess.Popen([ROOT/'cortex-bin','--rank-lines',db],
        env={'HOME':str(db.parent),'PATH':''},stdin=subprocess.PIPE,stdout=subprocess.PIPE))
    def check(risk):
        before=c.serialize()
        oracle=_cortex_modules()[1](s,semantic_weight=0.0,semantic_pool=1,semantic_model_id=None,semantic_floor=0.0)
        oracle.density_budget_enabled=False
        query='orange harbor signal'
        rows=oracle.search(query,limit=6,token_budget=700,graph_depth=1)
        expected=[x.as_dict() for x in rows]
        native=json.loads(subprocess.check_output([ROOT/'cortex-bin','--db',db,'search',query],
                           env={'HOME':str(db.parent),'PATH':''},timeout=10))
        assert len(expected)==2 and all(row['components']['contradiction_risk']==risk for row in expected),len(expected)
        assert [x['id'] for x in expected]==[x['id'] for x in native]
        for a,b in zip(expected,native):
            assert abs(a['score']-b['score'])<0.00006,(risk,a['score'],b['score'])
            for key in ('contradiction_risk','shadow_score','shadow_score_delta','graph'):
                assert abs(a['components'][key]-b['components'][key])<0.00006,(risk,key,a['components'][key],b['components'][key])
        reader.stdin.write((query+'\n').encode())
        reader.stdin.flush()
        assert select.select([reader.stdout],[],[],6)[0]
        streamed=json.loads(reader.stdout.readline())
        control=oracle.search(query,limit=10,token_budget=1000000,graph_depth=0)
        assert [item['id'] for item in streamed]==[item.memory['id'] for item in control]
        for item,ref in zip(streamed,control,strict=True):
            assert abs(item['score']-ref.score)<0.00006,(item['score'],ref.score)
        assert c.serialize()==before
    check(0)
    assert s.add_edge(left,right,'contradicts',evidence_type='legacy_unattributed',explanation='Synthetic')
    check(1)
    first,second=c.execute('SELECT src_id,dst_id FROM edges').fetchone()
    now=datetime.now(timezone.utc).replace(microsecond=0)
    eq.adopt(s,at=now+timedelta(days=1))
    check(1)
    eq.adopt(s,at=now-timedelta(days=1))
    check(0)
    for key in ('one','two'):
        s.add_edge(left,right,'contradicts',evidence_type='manual',evidence_key=key,explanation='Synthetic')
        check(0)
    eq.release(s,second,first,'contradicts')
    check(0)
    eq.release(s,first,second,'contradicts')
    check(1)
    with c: c.execute("DELETE FROM edge_quarantine WHERE key!='__epoch__'")
    s.add_edge(left,right,'contradicts',evidence_type='user_feedback',evidence_key='three',explanation='Synthetic')
    check(1)
    reader.stdin.close()
    assert reader.wait(timeout=6)==0
    expected=eq.report(s)
    assert read(db,'edge-quarantine')==[expected]
    other=db.parent/'script.db'
    target=sqlite3.connect(other)
    c.backup(target)
    target.close()
    script=Path(os.environ['CORTEX_SRC'])/'scripts/edge_quarantine.py'
    output=subprocess.check_output([sys.executable,'-B',script,'--db',other],text=True)
    assert output==f"epoch {expected['adopted_at']}: 1 edges, 0 grandfathered, 1 created after the epoch, witness bar 2\n"
    with c:
        c.execute("UPDATE memories SET scope_json=json_object('channel','amber') WHERE id=?",(second,))
    got=json.loads(subprocess.check_output([ROOT/'cortex-bin','--db',db,'search','orange harbor signal'],
                        env={'HOME':str(db.parent),'PATH':''}))
    assert len(got)==1 and got[0]['id']==first and got[0]['components']['contradiction_risk']==0
    print('Nine paired contradiction scores and graph components, scoped peer exclusion and script counts')
