"""Check the per-file ledger, not implementation completeness."""
import hashlib,json,os,re,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[2]
manifest=json.loads((root/'docs/parity/manifest.json').read_text())
base=Path(os.environ['CORTEX_SRC'])
assert subprocess.check_output(['git','-C',base,'rev-parse','HEAD'],text=True).strip()==manifest['source']['commit']
ledger=(root/'tests/parity/REQUESTS.md').read_text()
counts={'provider-hermes':14,'admission':40,'cognition':46}
for name,count in counts.items():
    section=ledger.split('### '+name+'\n',1)[1].split('\n### ',1)[0]
    paths=re.findall(r'^\| `([^`]+)` \| [^|]+ \|$',section,re.M)
    files=next(item['files'] for item in manifest['subsystems'] if item['id']==name)
    assert len(paths)==len(set(paths))==len(files)==count
    assert sorted(paths)==sorted(item['path'] for item in files)
    for item in files:
        assert hashlib.sha256((base/item['path']).read_bytes()).hexdigest()==item['sha256'],item['path']
print('ledger and pinned source bytes matched',counts)
