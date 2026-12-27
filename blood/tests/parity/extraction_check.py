"""Feed the actual extractors and compare the pinned script's success/failure exit."""
import os,sys
from lifecycle import fixture,module,json,subprocess
from reader import ROOT,Path

with fixture() as (s,db,c):
    oracle=module('extraction_regression')
    path=db.parent/'cases.jsonl'
    rows=[]
    def case(text,want='',kind='',forbid=(),role='user'):
        return dict(turns=[dict(role=role,text=text)],expect=[dict(contains=want,kind=kind)] if want else [],forbid=list(forbid))
    def native(data):
        return subprocess.run([ROOT/'cortex-bin','--extraction-check'],text=True,input=json.dumps(data),capture_output=True,
            env={'HOME':str(db.parent),'PATH':''},timeout=12)
    def check(status):
        path.write_text(''.join(json.dumps(x)+'\n' for x in rows))
        expected=oracle.suite(path=path)
        ref=subprocess.run([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/extraction_regression.py','--fixture',path],text=True,capture_output=True,timeout=15)
        got=native(rows)
        assert ref.returncode==got.returncode==status,(ref.stdout,ref.stderr,got.stdout,got.stderr)
        expected.pop('failures')
        expected['results']=[{k:len(x[k]) for k in ('extracted','missing','forbidden')} for x in expected['results']]
        assert json.loads(got.stdout)==expected,(got.stdout,expected)
        assert not got.stderr and 'harbor' not in got.stdout
    rows.extend([case('I prefer green apples.','apples, GREEN','preference'),case('Hello','',forbid=['greeting']),
                 case('The project requires the chart in 4 days.','chart project'),
                 case('The fix was verified with a clean restart.','',role='assistant')])
    check(0)
    rows[0]['turns'].extend(rows[2]['turns'])
    rows.extend([case('I prefer green apples.','green','identity',['green apples']),
                 case('The project requires a harbor map.','a x','',['map harbor','harb']),
                 case('Remember that the harbor gate closes at sunset.','nonexistent','',['sunset'])])
    check(1)
    for bad in [[],{},[case('x',role='system')],[case('x'*4097)],[case('x',want='a'*257)]]:
        got=native(bad)
        assert got.returncode==2 and not got.stdout and not got.stderr
    print('Two paired fixture suites: expected and forbidden sets, kind, token boundaries, multi-turn, exits 0/1; five malformed refusals')
