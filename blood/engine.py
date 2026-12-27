"""Offline POSIX event storage and optional BGE encoder. Ranking lives in Blood."""
import fcntl, os, stat, subprocess
from functools import lru_cache
from pathlib import Path
MAGIC=b'CORTEX-BLOOD-LOG-v1\n'
LIMIT=32*1024*1024
WRITE={'remember','correct','archive','restore','link','unlink','feedback'}
READ={'discover','copies','history','recall','neighbors','search'}

def fields(*xs):
    if not all(x.isprintable() and x.strip() for x in xs):raise ValueError('Expected printable nonempty fields')
    return ('\t'.join(xs)+'\n').encode()

def native(data):
    p=subprocess.run([Path(__file__).with_name('cortex-bin')],input=data,stdout=subprocess.PIPE,timeout=45,check=True)
    lines=p.stdout.decode().splitlines()
    if 'ERROR' in lines:raise ValueError('Rejected operation or invalid log')
    return lines

@lru_cache(maxsize=1)
def encoder(folder):
    import numpy as np, onnxruntime as ort
    from tokenizers import Tokenizer
    p=Path(folder);tok=Tokenizer.from_file(str(p/'tokenizer.json'));tok.enable_truncation(max_length=256)
    cfg=ort.SessionOptions();cfg.intra_op_num_threads=2;cfg.inter_op_num_threads=1
    session=ort.InferenceSession(str(p/'model_optimized.onnx'),cfg,providers=['CPUExecutionProvider'])
    @lru_cache(maxsize=4096)
    def embed(text):
        v=tok.encode(text);ids=np.array([v.ids],dtype=np.int64)
        inp={'input_ids':ids,'attention_mask':np.ones_like(ids),'token_type_ids':np.zeros_like(ids)}
        a=session.run(None,{x.name:inp[x.name] for x in session.get_inputs()})[0][0,0,:].copy()
        if a.shape!=(384,) or not np.isfinite(a).all() or np.linalg.norm(a)==0:raise ValueError('Invalid embedding')
        return a/np.linalg.norm(a)
    return embed

def hints(data,scope,query,folder):
    encode=encoder(folder);v=encode('Represent this sentence for searching relevant passages: '+query);out=[]
    for row in native(data+fields('active',scope,'-','-')):
        kind,uid,text=row.split('\t');assert kind=='ROW'
        sim=float(v@encode(text))
        if sim>=0.60:out.append((sim,uid))
    return b''.join(fields('hint',scope,uid,str(min(200,round(sim*200)))) for sim,uid in sorted(out,reverse=True)[:10])

def execute(path,op,scope,key,payload='-',model=None):
    if op not in WRITE|READ:raise ValueError('Unknown operation')
    line=fields(op,scope,key,payload);write=op in WRITE
    flags=os.O_NOFOLLOW|os.O_NONBLOCK|(os.O_RDWR|os.O_APPEND if write else os.O_RDONLY)
    try:fd=os.open(path,flags)
    except FileNotFoundError:
        if op!='remember':raise ValueError('Missing log')
        fd=os.open(path,flags|os.O_CREAT|os.O_EXCL,0o600)
        os.write(fd,MAGIC);os.fsync(fd)
    with os.fdopen(fd,'rb') as f:
        fcntl.flock(fd,fcntl.LOCK_EX if write else fcntl.LOCK_SH);st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1 or st.st_size>LIMIT:raise ValueError('Expected private local log <=32 MiB')
        f.seek(0)
        if f.readline()!=MAGIC:raise ValueError('Wrong file format')
        data=f.read()
        for event in data.split(b'\n')[:-1]:
            if event.split(b'\t',1)[0].decode() not in WRITE or event.count(b'\t')!=3 or not all(x.decode().isprintable() and x.strip() for x in event.split(b'\t')):raise ValueError('Bad log event')
        if data and not data.endswith(b'\n'):raise ValueError('Torn log')
        if not write:fcntl.flock(fd,fcntl.LOCK_UN)
        scores=hints(data,scope,payload,model) if model and op=='search' else b''
        result=native(data+scores+line)
        if not write:return result
        if result or st.st_size+len(line)>LIMIT:raise ValueError('Cannot append')
        if os.write(fd,line)!=len(line):raise OSError('Short write')
        os.fsync(fd);return ['OK']
