"""Cold local probes. One operation per subsystem, not a throughput estimate."""
import hashlib, json, os, sqlite3, statistics, subprocess, sys, tempfile, time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tests/parity'))
from schema import isolate

# Compare process to process, excluding fixture creation, including interpreter,
# package initialization, argument handling and serialization. No plugin discovery.
ARM='''import sys,json
from python_arm import _cortex_modules
Store,Retriever=_cortex_modules()
mode,db,*args=sys.argv[1:]
if mode=='cli':
    from _cortex_bench_src import cli
    sys.argv=['cortex-memory','--db',db,*args]
    raise SystemExit(cli.main())
if mode=='plan':
    from _cortex_bench_src.cognition import plan_recall
    value=plan_recall(args[0]).as_dict()
elif mode=='policy':
    from _cortex_bench_src.sensitive_policy import decide
    value=decide(args[3],version=int(args[0]),action=args[1],consent={args[2]:True}).as_dict()
    del value['content_hash']
elif mode=='paired':
    from _cortex_bench_src.bootstrap_gate import from_hits
    from dataclasses import asdict
    value=asdict(from_hits(*[list(map(int,x)) for x in args]))
else:
    s=Store(db)
    if mode=='devices':
        from _cortex_bench_src.device_namespaces import visible
        value=visible(s,args[0])
    elif mode=='graph':value=s.association_scores({args[0]:1.0},depth=1)
    else:
        engine=Retriever(s,semantic_weight=0,semantic_model_id=None)
        engine.density_budget_enabled=False
        if mode=='provider':
            from _cortex_bench_src import cognition,metacognition
            p=cognition.plan_recall(args[0])
            hits=engine.search(args[0],limit=p.limit,token_budget=p.token_budget,graph_depth=0)
            value=[p.as_dict(),[x.memory['id'] for x in hits],[metacognition.assess_retrieval(x).as_record() for x in hits]]
        else:
            value=[x.memory['id'] for x in engine.search(args[0],limit=10,token_budget=1000000,graph_depth=0)]
    s.close()
print(json.dumps(value))'''


def run(tmp):
    binary=ROOT/'cortex-bin'
    digest=lambda:hashlib.sha256(binary.read_bytes()).hexdigest()
    before=digest()
    store=isolate(str(tmp))(tmp/'seed.db')
    ids=[store.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',approval_state='operator_approved',storage_policy='explicit')[0] for body in ('The cedar workshop uses violet lanterns.','Ceramic roofs protect the orchard.')]
    assert store.add_edge(*ids,'related',evidence_type='manual',explanation='Fictional pair')
    store.record_memory_trace_decision(task_id='sample',session_id=None,goal='fixture',context_summary='catalog',task_type='general',recall_mode='default',retrieval_used=True,retrieval_reason='fixture',queries=['lantern'],candidate_memories=[dict(memory_id=ids[0],selected=True)])
    q='cedar workshop'
    cases={'cli-api':('cli',['harness-contract']), 'provider-hermes':('provider',[q]),
        'storage':('cli',['stats']), 'retrieval':('rank',[q]), 'admission':('cli',['write-decisions','--summary']),
        'cognition':('plan',[q]), 'relations-entities':('graph',[ids[0]]), 'lifecycle':('cli',['pruning-report']),
        'sync-federation':('devices',['west']), 'viewer':('cli',['panel','--task-id','sample']),
        'observability':('cli',['traces','--summary']), 'evaluation':('paired',['01'*32,'11'*32]),
        'security-privacy':('policy',['1','recall','-','a fictional mortgage']),
        'operations':('cli',['status']), 'rust-service':('rust',['sleep-status','--json'])}
    subs=json.loads((ROOT/'docs/parity/manifest.json').read_text())['subsystems']
    assert set(cases)=={s['id'] for s in subs}
    results={}
    for name,(mode,args) in cases.items():
        values=[];times=[]
        for i,native in enumerate([False,True,True,False]):
            home=tmp/f'{name}-{i}';home.mkdir(mode=0o700)
            db=home/'test.db';dest=sqlite3.connect(db);store._conn.backup(dest);dest.close();db.chmod(0o600)
            env=dict(PATH='',HOME=str(home),HERMES_HOME=str(home),CORTEX_HOME=str(home),CORTEX_DB=str(db),CORTEX_SRC=os.environ['CORTEX_SRC'],CORTEX_SEMANTIC_WEIGHT='0',CORTEX_LIVE_DISCOVERY='0',CORTEX_PRELOAD='0',CORTEX_MODEL_DIR=str(home/'none'),CORTEX_PYDEPS=str(home/'none'))
            prefix={'provider':['--provider','cortex',db],'rank':['--read-db',db,'rank'],'plan':['--plan'],'graph':['--read-db',db,'association'],'devices':['--sync',db,'visible'],'paired':['--paired-hits'],'policy':['--policy']}.get(mode,['--db',db])
            cmd=[binary,*prefix,*args] if native else ([os.environ['ORACLE'],*prefix,*args] if mode=='rust' else [sys.executable,'-B','-c',ARM,mode,db,*args])
            start=time.perf_counter_ns()
            out=subprocess.check_output(cmd,env=env,cwd=ROOT,timeout=30,text=True)
            times.append(round((time.perf_counter_ns()-start)/1e6,3))
            obj=out if args[0] in ('panel','status') else json.loads(out)
            if name=='storage': assert obj.pop('db_path')==str(db)
            if native:
                if mode=='provider':obj=[obj['plan'],[x['id'] for x in obj['rows']],obj['shadow']]
                elif mode=='rank':obj=[x['id'] for x in obj]
                elif mode=='graph':obj={x['id']:x['score'] for x in obj}
            values.append(obj)
        if mode=='graph':values=[{k:round(v,10) for k,v in x.items()} for x in values]
        if mode=='paired':
            assert values[1] and values[1].keys()<=values[0].keys()
            values=[{k:x[k] for k in values[1]} for x in values]
        if not all(x==values[0] for x in values):
            for other in values[1:]:
                if other!=values[0]:
                    print(name,[(k,v,other.get(k)) for k,v in values[0].items() if v!=other.get(k)][:3] if isinstance(other,dict) else [values[0],other],file=sys.stderr)
                    break
            raise AssertionError(name)
        results[name]=dict(operation=args[0] if mode in ('cli','rust') else mode,reference='rust' if mode=='rust' else 'python',abba_ms=times,reference_ms=statistics.median(times[::3]),native_ms=statistics.median(times[1:3]))
    store.close();assert digest()==before
    return dict(binary_sha256=before,cases=results)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:print(json.dumps(run(Path(folder)),indent=2))
