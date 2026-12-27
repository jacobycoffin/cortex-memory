from pathlib import Path
import tempfile,subprocess,os
with tempfile.TemporaryDirectory() as d:
    path=Path(d)/'demo.log'
    def check(*args,ok=True):
        r=subprocess.run([os.getenv('TEST_CORTEX','./cortex-bin'),path,*args],capture_output=True,text=True)
        assert (r.returncode==0)==ok,(args,r)
        return r.stdout.strip()
    check('remember','garden','plant','Basil in April')
    original=path.read_bytes()
    check('remember','garden','plant','overwrite',ok=False)
    check('correct','garden','plant','red\nblue',ok=False)
    assert original==path.read_bytes()
    check('correct','garden','plant','Basil in May')
    assert check('recall','garden','-','April')=='MISS'
    assert check('recall','other','-','May')=='MISS'
    check('archive','garden','plant');assert check('recall','garden','-','May')=='MISS'
    check('restore','garden','plant');assert check('recall','garden','-','May')=='HIT\tplant\t1\tBasil in May'
    assert check('history','garden','plant')=='REV\tfalse\tBasil in April\nREV\ttrue\tBasil in May'
    path.write_bytes(b'not a log');check('remember','garden','plant','new',ok=False);assert path.read_bytes()==b'not a log'
    print('persistent replay, corrections, isolation, archive/restore, rejection: PASS')