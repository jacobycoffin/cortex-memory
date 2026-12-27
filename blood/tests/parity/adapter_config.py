"""Compare known provider settings without permitting profile discovery or writes."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json
from unittest.mock import patch

with tempfile.TemporaryDirectory() as tmp:
    isolate(tmp)
    from _cortex_bench_src import hermes_config as config
    home = Path(tmp)
    path = home/'config.yaml'
    def native(text, *args):
        return subprocess.run([ROOT/'cortex-bin','--adapter-preview',*args],
                              input=text, capture_output=True, text=True, timeout=5,
                              env={'HOME':tmp,'HERMES_HOME':tmp,'PATH':''})
    prefix='plugins:\n  cortex:\n    '
    cases=['', 'plugins:\n  other:\n    top_k: 30\n',
           '\ufeff'+prefix+'top_k: 2 # small\n    auto_capture: off\n    retrieval_threshold: 0.42',
           prefix+"memory_receipt_url: 'https://example.invalid/#view' # keep fragment",
           prefix+'primary_memory: "false"\n    token_budget: "123"\n    memory_receipts: yes',
           prefix+'memory_receipt_url: null\n    adaptive_recall: No\n    cold_after_days: -2',
           prefix+'top_k: 4\n  other:\n    top_k: 9\nmemory:\n  provider: example',
           prefix+'unrecognized: skip\n    db_path: "./fictional æ.db"',
           prefix+'top_k: 4\n    top_k: 17\n    # comment\n    semantic_fusion_weight: 2.25']
    for key,default in config.DEFAULTS.items():
        value={bool:'off' if default else 'on', int:'19',float:'0.65',str:'fictional'}[type(default)]
        cases.append(prefix+key+': '+value)
    count=0
    for text in cases:
        path.write_text(text)
        expected=config._read_config(home)
        with patch.object(config,'_load_yaml',side_effect=ImportError):
            fallback=config._read_config(home)
        for args,values in [((),expected),(('--fallback',),fallback)]:
            want={k:values.get(k,v) for k,v in config.DEFAULTS.items()}
            result=native(text,*args)
            assert result.returncode==0,(text,args,result.stderr)
            got=json.loads(result.stdout)
            assert got.keys()==want.keys()
            for key,v in want.items():
                assert got[key]==v and type(got[key]) is type(v),(text,key,args,got[key],v)
            count+=1
        assert path.read_text()==text
    for text in (prefix+'top_k: [2]',prefix+'nested:\n      top_k: 12',prefix+'db_path: "open',
                 prefix+'db_path: '+'sk-'+'proj-'+'a'*60,' '*65537):
        p=native(text)
        assert p.returncode==2 and not p.stdout and not p.stderr
    assert native('',str(home)).returncode==2
    assert json.loads(native('').stdout)==config.DEFAULTS  # ignores synthetic $HERMES_HOME/config.yaml
    print(count,'paired flat config previews; defaults, BOM, quotes, fallback, refusal and no discovery passed')
