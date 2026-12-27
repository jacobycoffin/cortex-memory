"""Compare the no-I/O provider ladder with fake environment values only."""
import itertools,json,os,subprocess,tempfile
from unittest.mock import patch
from schema import ROOT,isolate
with tempfile.TemporaryDirectory() as home:
    isolate(home)
    from _cortex_bench_src import model_choice,model_gate
    def actual(op,arg,env):
        raw=subprocess.check_output([ROOT/'cortex-bin',op,arg],env=env,text=True)
        assert 'synthetic-marker' not in raw
        return json.loads(raw)
    count=0
    for states in itertools.product(range(4),repeat=3):
        env={'PATH':'','HOME':home}
        for tier,state in zip(model_choice.LADDER,states):
            key=tier['tier'].upper()+'_TEST'
            if state>=1: env[tier['model_env']]='example-'+tier['tier']
            if state>=2:
                env[tier['endpoint_env']]='https://synthetic.invalid/example'
                env[tier['key_env']]=key
            if state>=3: env[key]='synthetic-marker'
        for pin in ('','fixture-pin'):
            expected=model_choice.choose(env=env,pin=pin).as_dict()
            assert actual('--choose-model',pin,env)==expected,(states,pin)
            count+=1
    gates=0
    for strict in ('off','on'):
        for custom in ({},{'CORTEX_WEAK_MODELS':'foo, b','CORTEX_STRONG_MODELS':'foo,bar,baz'}):
            env=dict(custom,CORTEX_STRONG_MODELS_STRICT=strict)
            with patch.dict(os.environ,env,clear=True):
                for model in (*model_gate.WEAK_PREFIXES,*model_gate.STRONG_PREFIXES,'','test','Foo','bar',' gpt-6-test '):
                    assert actual('--model-gate',model,env)=={'class':model_gate.classify(model),'may_auto_write':model_gate.may_auto_write(model)}
                    gates+=1
    print('model selection records',count,'write gates',gates)
