"""Exercise the pinned script and library with deterministic calendar boundaries."""
import os, sys
from datetime import date
from reader import ROOT, Path, isolate, tempfile, subprocess

with tempfile.TemporaryDirectory() as tmp:
    isolate(tmp)
    from _cortex_bench_src import anchoring
    env=dict(PATH='',HOME=tmp,HERMES_HOME=tmp,PYTHONDONTWRITEBYTECODE='1')
    def invoke(*args):
        return subprocess.run([ROOT/'cortex-bin','--anchor',*args],env=env,capture_output=True,text=True,timeout=5)
    count=0
    for day in ('2024-02-29','2026-01-31','2025-03-31','2025-12-31','2026-01-01','2024-03-01'):
        for text in ('Today, yesterday; TOMORROW. The day before yesterday!',
                     'next week last week LAST YEAR next month LAST MONTH',
                     'last Monday last Tuesday Last Wednesday next Thursday NEXT Friday next Saturday last Sunday',
                     '0 days ago in 1 day 2 days ago in 99 days 100 days ago in 100 days',
                     'Feb 29th, February 30, May 1st, Sept 2nd and December 3rd',
                     'Jan 1 Feb 2 Mar 3 Apr 4 May 5 Jun 6 Jul 7 Aug 8 Sep 9 Oct 10 Nov 11 Dec 12',
                     'today (2020-01-01) today yesterdayish, tomorrow_foo; the other week',
                     'last   Tuesday; in   08 days; 2  days ago, yesterday yesterday'):
            result=anchoring.anchor(text,at=date.fromisoformat(day))
            for body in (text,result.text):
                want=anchoring.anchor(body,at=date.fromisoformat(day))
                got=invoke('--at='+day,body)
                assert got.returncode==0 and got.stdout==f'{want.text}\nresolved: {want.describe()}\n',(day,body,got,want)
                count+=1
    for args in [[],['--at','2026-11-18','the deploy broke','last Tuesday'],['nothing to resolve'],['--at=2025-01-01','tomorrow']]:
        ref=subprocess.run([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts/anchoring.py',*args],env=env,cwd=tmp,capture_output=True,text=True,timeout=8)
        got=invoke(*args)
        assert (got.stdout,got.returncode)==(ref.stdout,ref.returncode),(ref,got)
        count+=1
    for args in [('--at','2026-02-29','text'),('password='+'x'*32,),('x'*8193,)]:
        got=invoke(*args)
        assert got.returncode==2 and not got.stdout
    print(count,'calendar and script comparisons, invalid date, credential and size controls passed')
