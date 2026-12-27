"""Offline text-only attribution evidence, never grade a live answer."""
import os
import sys
import sqlite3
from lifecycle import fixture,module,json,subprocess
from reader import Path,read
from refusal import samples

with fixture() as (s,db,c):
    citations,attribution=module('citations'),module('attribution')
    ids=[]
    docs=['The harbor bridge uses blue lanterns every evening.',
          'A silver compass rests in the maple drawer.', 'A short line.']
    for body in docs:
        uid,fresh=s.add_memory(body,source_type='benchmark',source_category='TOOL_VERIFIED',
            approval_state='operator_approved',storage_policy='explicit')
        assert fresh
        ids.append(uid)
    before=c.serialize()
    first,second,last=ids
    replies=[docs[0],docs[2],docs[0]+' '+docs[1], 'harbor BRIDGE, uses Blue lanterns.',
             'harbor bridge uses blue', 'harbor bridge never uses blue lanterns',
             f'[m:{first[:8]}] '+docs[0], f'<memory: {second}> [{last[:10]}]',
             f'[ memory  {first[:8]} ]', f'[M:{first[:8]}]',f'[m:{last[:7]}]', f'[{first}] [{first}]']
    other=db.parent/'other.db'
    target=sqlite3.connect(other)
    c.backup(target)
    target.close()
    for i,text in enumerate(replies):
        expected=citations.detect(s,text,ids)
        got,=read(db,'citation-check',json.dumps([text,*ids]))
        assert got==dict(considered=len(ids),cited=[[x.memory_id,x.method] for x in expected.cited],
                         sentence=expected.describe()),(text,got,expected)
        if i in (0,4,6,7):
            script=Path(os.environ['CORTEX_SRC'])/'scripts/citations.py'
            out=subprocess.check_output([sys.executable,'-B',script,'--db',other,'--reply',text,'--ids',','.join(ids)],text=True)
            assert got['sentence']+'\n'==out
    receipt='Cortex memory: M:ab12cd34'
    cases=['', 'Ordinary content.  ', receipt, receipt+'\n'+receipt,receipt+', M:deadbeef',
           receipt+', M:deadbeef, M:deadbeef, M:deadbeef','M:AB12CD34 and M:ab12cd34',
           'Cortex recall: 1 memory recalled','Cortex recall: 20 memories recalled',
           'Cortex recall: [3 memories recalled · View trace](https://example.invalid/trace)',
           attribution.format_memory_receipt(ids),attribution.format_memory_receipt(ids,'https://example.invalid/')]
    for item in cases:
        for text in (item,'First line.\n'+item+'\nFinal line. '):
            got,=read(db,'receipt-preview',text)
            assert got==dict(stripped=attribution.strip_memory_receipt(text),
                             references=attribution.referenced_memory_prefixes(text),
                             receipt=attribution.memory_receipt_prefixes(text)),(text,got)
    for fragment in samples:
        read(db,'receipt-preview',fragment,reject=True)
    assert c.serialize()==before
    with c:
        c.execute("UPDATE memories SET scope_json=json_object('channel','amber') WHERE id=?",(first,))
    text=f'[m:{first}]'
    assert citations.detect(s,text,ids).cited
    read(db,'citation-check',json.dumps([text,*ids]),reject=True)
    with c:
        c.execute("UPDATE memories SET scope_json='{}' WHERE id=?",(first,))
        c.execute("UPDATE memory_recall_memberships SET revoked_at='2024-01-01' WHERE memory_id=?",(first,))
    read(db,'citation-check',json.dumps([text,*ids]),reject=True)
    print('12 paired marker/phrase verdicts, four script explanations, 24 receipt controls and restricted root refusals')
