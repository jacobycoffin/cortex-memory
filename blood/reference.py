"""Equivalent micro-engine for comparison, NOT the production Cortex."""
import re,sys
from collections import defaultdict

def terms(t):
    return set(re.findall(r'[a-z0-9\x80-\U0010ffff]+',t.translate(str.maketrans('ABCDEFGHIJKLMNOPQRSTUVWXYZ','abcdefghijklmnopqrstuvwxyz'))))

def replay(lines):
    latest={};rows=[];post=defaultdict(list)
    for line in lines:
        f=line.rstrip('\n').split('\t')
        if len(f)!=4 or not f[1].strip(): yield 'ERROR';continue
        op,scope,uid,text=f;key=scope,uid
        if op=='recall':
            scores=defaultdict(int)
            for w in terms(text):
                for i in post.get((scope,w),()):
                    if rows[i][2]: scores[i]+=1
            if not scores:yield 'MISS';continue
            n=max(scores,key=lambda i:(scores[i],i))
            yield f'HIT\t{rows[n][0][1]}\t{scores[n]}\t{rows[n][1]}'
        elif not uid.strip(): yield 'ERROR'
        elif op=='history':
            if key not in latest:yield 'MISS'
            for k,t,live in rows:
                if k==key:yield f'REV\t{str(live).lower()}\t{t}'
        elif op in ('archive','restore') and key in latest:rows[latest[key]][2]=op=='restore'
        elif text.strip() and ((op=='remember' and key not in latest) or (op=='correct' and key in latest)):
            if key in latest:rows[latest[key]][2]=False
            latest[key]=len(rows)
            for w in terms(text):post[scope,w].append(len(rows))
            rows.append([key,text,True])
        else:yield 'ERROR'
if __name__=='__main__':
    for line in replay(sys.stdin):print(line)
