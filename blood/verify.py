import sys,random,time,statistics,subprocess as sp,json
from pathlib import Path
from reference import replay
binary=['./cortex-bin'];python=[sys.executable,'-I','reference.py']
def call(cmd,text):
    return sp.run(cmd,input=text.encode(),stdout=sp.PIPE,check=True,timeout=45).stdout
cases=[('remember a x blue;recall b - blue','MISS'),('remember a x blue;correct a x red;recall a - blue','MISS'),('remember a x red;remember a y red;recall a - red','HIT\ty\t1\tred'),('remember a x blue;archive a x -;restore a x -;recall a - BLUE','HIT\tx\t1\tblue'),('remember a x café;recall a - café','HIT\tx\t1\tcafé'),('remember a x red;remember a x new','ERROR'),('correct a x blue','ERROR'),('remember a x red;correct a x blue;history a x -','REV\tfalse\tred\nREV\ttrue\tblue'),('broken','ERROR')]
for s,expected in cases:
    assert call(binary,s.replace(' ','\t').replace(';','\n')).decode()==expected+'\n',s
rng=random.Random(123);events=[]
for i in range(10000):events.append(f'remember\tp{i%8}\tm{i}\tItem {i} group{i%313} tag{rng.randrange(100)}')
for i in range(0,10000,10):events.append(f'correct\tp{i%8}\tm{i}\tChanged note {i} tag{rng.randrange(100)}')
for i in range(0,10000,15):events.append(f'archive\tp{i%8}\tm{i}\t-')
for i in range(3000):events.append(f'recall\tp{i%8}\t-\tGroup{i%313} tag{rng.randrange(100)}')
s='\n'.join(events)+'\n';expected=call(python,s);assert len(expected.splitlines())==3000 and call(binary,s)==expected
results={'blood':[],'python':[]}
for j in range(6):
    for name,cmd in [('blood',binary),('python',python)][::(-1)**j]:
        start=time.perf_counter();got=call(cmd,s);elapsed=time.perf_counter()-start;assert got==expected
        results[name].append(round(elapsed*1000,2))
print(json.dumps(dict(cases=len(cases),events=len(events),queries=3000,wall_ms=results,median_ms={k:round(statistics.median(v),2) for k,v in results.items()}),indent=2))
