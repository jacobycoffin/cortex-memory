"""Prove build targets and command dispatch; no Cargo ABI compatibility claim."""
from hashlib import sha256
import os
import tomllib
from lifecycle import fixture,subprocess,json,add
from reader import ROOT,Path

source=Path(os.environ['CORTEX_SRC'])/'rust'
target=ROOT/'.blood/rust-target'
pin=(target/'source').read_text().strip()
assert pin=='d084c8c95cda32f751a461fd72f43150e3ccfbcd'
artifacts={}
for line in (target/'digests').read_text().splitlines():
    digest,name=line.split()
    path=target/'debug'/name
    assert path.is_file() and not path.is_symlink() and sha256(path.read_bytes()).hexdigest()==digest
    artifacts[name]=path
workspace=tomllib.loads((source/'Cargo.toml').read_text())['workspace']
packages={}
bins={}
for member in workspace['members']:
    folder=source/member
    manifest=tomllib.loads((folder/'Cargo.toml').read_text())
    name=manifest['package']['name']
    assert not manifest['package']['publish']
    packages[name]={key for key,dep in manifest['dependencies'].items() if isinstance(dep,dict) and 'path' in dep}
    if (folder/'src/main.rs').is_file():
        for item in manifest.get('bin',[dict(name=name,path='src/main.rs')]):
            assert (folder/item['path']).is_file()
            bins[item['name']]=name
assert set(artifacts)==set(bins)=={'cortex-cli','cortex-view','cortex-http','cortex-rs'}
assert packages['cortex']=={'cortex-cli','cortex-view','cortex-http','cortex-store'}
assert all('cortex-store' in packages[k] for k in packages['cortex']-{'cortex-store'})
with fixture() as (s,db,c):
    add(s,'The harbor uses the amber compass.')
    before=c.serialize()
    def run(binary,args):
        return subprocess.check_output([binary,'--db',db,*args],env={'HOME':str(db.parent),'PATH':''},timeout=8)
    for op in ('status','sleep-status'):
        args=[op,'--json']
        values=[json.loads(run(exe,args)) for exe in (artifacts['cortex-cli'],artifacts['cortex-rs'],ROOT/'cortex-bin')]
        assert values[0]==values[1]==values[2],op
    assert c.serialize()==before
print('Five pinned crates, four built targets, standalone and combined JSON dispatch vs Blood; HTTP/view routes paired separately')
