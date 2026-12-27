"""Account for every parser name without counting unsupported commands as passes."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json
import ast, hashlib, os

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    db=Path(tmp)/'cli.db'
    store=Store(db);db.chmod(0o600)
    base=Path(os.environ['CORTEX_SRC'])
    source=ast.parse((base/'cli.py').read_text())
    names=sorted(n.args[0].value for n in ast.walk(source) if isinstance(n,ast.Call)
                 and getattr(n.func,'attr','')=='add_parser')
    ledger=json.loads((ROOT/'tests/parity/fixtures/cli_commands.json').read_text())
    partial=ledger['integrated_subsets']
    missing=sum(ledger['missing'].values(),[])
    assert len(set(names))==len(names) and sorted(partial+missing)==names
    version=store._conn.execute('pragma data_version').fetchone()[0]
    for cmd in names:
        # No invocation of Python maintenance, judgment, training or activation.
        args=['--db',db,cmd,'--invalid-option','--invalid-option','--invalid-option','--invalid-option','--invalid-option']
        if cmd in missing: args=args[:3]
        p=subprocess.run([ROOT/'cortex-bin',*args],env={'HOME':tmp,'PATH':''},capture_output=True,timeout=5)
        assert p.returncode==2 and not p.stdout and not p.stderr,cmd
    assert version==store._conn.execute('pragma data_version').fetchone()[0]
    store.close()
    manifest=json.loads((ROOT/'docs/parity/manifest.json').read_text())
    paths=[entry for g in manifest['subsystems'] if g['id'] in ('cli-api','sync-federation','viewer') for entry in g['files']]
    assert len(paths)==len({e['path'] for e in paths})==49
    for entry in paths:
        assert hashlib.sha256((base/entry['path']).read_bytes()).hexdigest()==entry['sha256']
    print(f'{len(paths)} pinned inputs; {len(names)} CLI names: {len(partial)} partial, {len(missing)} missing. Rejection matrix only.')
