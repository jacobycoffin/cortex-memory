"""Layer merge after independent synthetic search; no transport or promotion."""
import itertools
from types import SimpleNamespace
from reader import Path, ROOT, tempfile, isolate, subprocess, json, _cortex_modules

with tempfile.TemporaryDirectory() as home:
    Store=isolate(home)
    from _cortex_bench_src import fleet
    items=[]
    expected=[]
    common='The amber lantern has a brass switch.'
    query='amber lantern'
    for layer,bodies in [('local',[common,'The amber lantern uses a ceramic wick.','Copper hooks hold the amber lantern.']),
                         ('shared',[common.upper(),'Smoke rises above the amber lantern.','A blue door guards the amber lantern.', 'The amber lantern illuminates the courtyard.'])]:
        db=Path(home)/f'{layer}.db'
        s=Store(db);db.chmod(0o600)
        for body in bodies:s.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')
        engine=_cortex_modules()[1](s,semantic_weight=0,semantic_model_id=None)
        engine.density_budget_enabled=False
        hits=engine.search(query,limit=6,token_budget=700,graph_depth=1)
        rows=json.loads(subprocess.check_output([ROOT/'cortex-bin','--db',db,'search',query],env={'HOME':home,'PATH':''},timeout=8))
        assert rows==[h.as_dict() for h in hits] and len(rows)==len(bodies)
        for row in rows:
            items.append(dict(layer=layer,content=row['content'],score=row['score'],estimated_tokens=row['estimated_tokens']))
            expected.append(fleet.FleetHit(memory=row,layer=layer,score=row['score'],estimated_tokens=row['estimated_tokens'],tenant='synthetic'))
        s.close()
    def call(payload):
        return subprocess.run([ROOT/'cortex-bin','--merge-slots'],input=json.dumps(payload),capture_output=True,text=True,env={'HOME':home,'PATH':''},timeout=8)
    count=0
    for limit,budget,share in itertools.product([1,3,5,8],[0,30,61,900],[0,0.5,1]):
        config=fleet.FleetConfig(tenant='synthetic',local_db=Path(home)/'local.db',shared_max_share=share)
        merged=fleet.FleetMemory._merge(SimpleNamespace(config=config),expected,limit=limit,token_budget=budget)
        data=dict(hits=items,limit=limit,token_budget=budget,shared_max_share=share)
        p=call(data)
        assert p.returncode==0 and not p.stderr
        assert json.loads(p.stdout)==[expected.index(hit) for hit in merged],(limit,budget,share,p.stdout)
        assert not any(hit.layer=='shared' and hit.memory['content']==common.upper() for hit in merged)
        count+=1
    for changes in [dict(content='password='+'x'*32),dict(layer='foreign')]:
        p=call(dict(data,hits=[dict(items[0],**changes)]))
        assert p.returncode==2 and not p.stdout and not p.stderr
    print(count,'paired layered search selections, local precedence and share/token caps passed')
