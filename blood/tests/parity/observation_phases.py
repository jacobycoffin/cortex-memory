"""Real local CLI intervals with the independent phase report reader."""
import json
import runpy
import subprocess
from lifecycle import fixture
from reader import ROOT, read

with fixture() as (store, db, c):
    env = dict(PATH='', HOME=str(db.parent), CORTEX_BLOOD_PHASES='stderr')
    records = []
    def invoke(*args, reject=False, **changes):
        proc = subprocess.run([ROOT/'cortex-bin',*args],env={**env,**changes},
                              capture_output=True,text=True,timeout=10)
        assert proc.returncode == int(reject), (args[0],proc.returncode)
        return proc.stderr

    def record(phase,*args,reject=False):
        line = invoke(*args,reject=reject)
        sample = json.loads(line)
        assert set(sample)=={'version','phase','duration_ms','ok'}
        assert sample['phase']==phase and sample['duration_ms']>=0
        assert sample['version']==1 and sample['ok'] is not reject
        records.append(sample)

    record('write','--write-db',db,'remember','private','The violet lamp is in the workshop.')
    search=('--provider','cortex',db,'violet lamp')
    record('recall',*search)
    record('consolidate','--lifecycle',db,'shadow')
    record('prune','--lifecycle',db,'prune','missing',reject=True)
    assert not invoke(*search,CORTEX_BLOOD_PHASES='')
    candidate=json.loads(invoke(*search,CORTEX_BLOOD_TRACE='stderr'))
    assert candidate['surface']=='provider' and 'phase' not in candidate
    path=db.parent/'samples.jsonl'
    path.write_text(''.join(json.dumps(r)+'\n' for r in records))
    ref=runpy.run_path(str(ROOT.parent/'scripts/cortex_trace_report.py'))
    samples=ref['load_records'](path)
    assert samples==records
    summary=ref['summarize'](samples,ref['DEFAULT_BUDGETS_MS'])
    actual,=read(db,'observe-phases',json.dumps(samples))
    assert actual['phases']==summary['phases'] and actual['runs']==4
    print('PASS four measured CLI phases, refusal, disabled output, candidate stream priority and pinned report')
