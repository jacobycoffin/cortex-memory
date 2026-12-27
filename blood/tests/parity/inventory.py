"""Check per-path accountability and pinned bytes, never count a blocker as a pass."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess

root = Path(__file__).resolve().parents[2]
base = Path(os.environ['CORTEX_SRC'])
manifest = json.loads((root/'docs/parity/manifest.json').read_text())
assert subprocess.check_output(['git','-C',base,'rev-parse','HEAD'],text=True).strip() == manifest['source']['commit']
ledger = Path(__file__).with_name('INVENTORY.md').read_text()
other = {'provider-hermes','admission','cognition','storage','cli-api','sync-federation','viewer'}
blocks = set(re.findall(r'^\* \*\*([A-Z]\d+)\*\* — .+$', ledger, re.M))
sections = re.split(r'^### ([a-z-]+)\n',ledger,flags=re.M)
rows = dict(zip(sections[1::2],sections[2::2]))
assert len(rows)==len(sections[1::2])==8
seen = set()
used = set()
for group in manifest['subsystems']:
    key = group['id']
    if key in other:
        continue
    entries = re.findall(r'^\| `([^`]+)` \| ([A-Z]\d+) \|$',rows.pop(key),re.M)
    expected = {f['path']:f['sha256'] for f in group['files']}
    assert len(entries)==len(expected)==group['file_count'],key
    for path, code in entries:
        assert path not in seen and code in blocks, (path,code)
        assert hashlib.sha256((base/path).read_bytes()).hexdigest()==expected.pop(path),path
        seen.add(path)
        used.add(code)
    assert not expected
assert not rows and used==blocks and len(seen)==261
assert len(seen)+sum(g['file_count'] for g in manifest['subsystems'] if g['id'] in other)==427
print(f'{len(seen)} residual paths verified; {len(blocks)} documented dependency groups, NOT parity passes')
