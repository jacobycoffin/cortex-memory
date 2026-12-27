"""Run with CORTEX_SRC, CORTEX_BLOOD_MODEL and CORTEX_ORT_LIB set."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
root = Path(__file__).resolve().parents[2]
binary = root / 'cortex-bin'
model = os.environ['CORTEX_BLOOD_MODEL']
sys.path.insert(0, os.environ['CORTEX_SRC'])
texts = json.loads(Path(__file__).with_name('fixtures').joinpath('bge.json').read_text())
texts.append('river ' * 300 + 'forest ' * 300)
with tempfile.TemporaryDirectory() as tmp:
    os.environ.update(HOME=tmp, HERMES_HOME=tmp, CORTEX_HOME=tmp, CORTEX_LIVE_DISCOVERY='0')
    # Python appends sidecars, it does not replace earlier modules. Use a
    # private launch tree and resolve only a preselected library inside it.
    os.environ.pop('CORTEX_PYDEPS',None)
    import runpy
    import shutil
    from unittest.mock import patch
    installer = runpy.run_path(str(Path(os.environ['CORTEX_SRC'])/'scripts/download_embedding_model.py'))
    staging = Path(tmp)/'staging'
    staging.mkdir()
    def verify(ok):
        result = subprocess.run([binary, '--verify-bge', staging], env={'HOME':tmp,'PATH':''},
                                text=True, capture_output=True, timeout=10)
        assert result.returncode == (0 if ok else 1) and not result.stderr
        assert result.stdout == (installer['MODEL_REVISION']+'\n' if ok else '')
    verify(False)
    for name, digest in installer['MODEL_FILES'].items():
        target = staging/name
        shutil.copyfile(Path(model)/name, target)
        assert installer['file_sha256'](target) == digest
    with patch('urllib.request.urlopen', side_effect=AssertionError('unexpected network')):
        installer['download_model'](staging)
    verify(True)
    for name, digest in installer['MODEL_FILES'].items():
        target = staging/name
        with target.open('r+b') as stream:
            original = stream.read(1)
            stream.seek(0)
            stream.write(bytes([original[0] ^ 1]))
        changed = installer['file_sha256'](target)
        assert changed != digest
        verify(False)
        assert installer['file_sha256'](target) == changed
        target.unlink()
        target.symlink_to(Path(model).resolve()/name)
        verify(False)
        target.unlink()
        shutil.copyfile(Path(model)/name, target)
    verify(True)
    print('Pinned cached model, same-size corruption and final symlink checks passed')
    import runtime_path
    sidecar=Path(tmp)/'cortex'/'pydeps'/f'py{sys.version_info.major}.{sys.version_info.minor}'
    assert runtime_path.sidecar_dir()==sidecar and runtime_path.ensure_runtime_path() is None
    lib=Path(os.environ['CORTEX_ORT_LIB']).resolve(strict=True)
    def provision(folder):
        path=folder/'onnxruntime'/'capi'/lib.name
        path.parent.mkdir(parents=True)
        path.symlink_to(lib)
        before=sys.path.copy()
        for _ in range(2):
            assert runtime_path.ensure_runtime_path()==str(folder)
            assert sys.path==before+[str(folder)]
        return str(path)
    default_lib=provision(sidecar)
    override=Path(tmp)/'alternative'
    os.environ['CORTEX_PYDEPS']=str(override)
    assert runtime_path.sidecar_dir()==override and runtime_path.ensure_runtime_path() is None
    override_lib=provision(override)
    from embeddings import Embedder
    import numpy as np
    encoder = Embedder(model, threads=2)
    log = Path(tmp) / 'private.log'
    env = dict(PATH=tmp, HOME=tmp, CORTEX_BLOOD_MODEL=model,
               CORTEX_ORT_LIB=default_lib, CORTEX_BLOOD_LOG=str(log),
               CORTEX_BLOOD_SCOPE='demo', CORTEX_BLOOD_WRITES='no')
    # Exercise launch-home resolution without a model override or Python on PATH.
    home_model = Path(tmp)/'models'/'bge-small-en-v1.5'
    home_model.parent.mkdir()
    home_model.symlink_to(Path(model).resolve(), target_is_directory=True)
    env['HERMES_HOME'] = tmp
    del env['CORTEX_BLOOD_MODEL']
    def cli(*args):
        return subprocess.check_output([binary, *args], env=env, text=True, timeout=30)
    for text in texts:
        expected = np.array(encoder.embed_one(text))
        # Compare the exact input sequence used by the reference session,
        # including special tokens and the 512-token truncation boundary.
        expected_ids = encoder._tokenizer.encode_batch([text])[0].ids
        assert json.loads(cli('--tokenize', text)) == expected_ids, text
        actual = np.array(json.loads(cli('--embed', text)))
        assert actual.shape == expected.shape == (384,)
        np.testing.assert_allclose(actual, expected, atol=2e-6, rtol=1e-5)
    doc, query = texts[:2]
    q = encoder.embed_one('Represent this sentence for searching relevant passages: ' + query)
    points = round(200 * np.dot(q, encoder.embed_one(doc)))
    assert points >= 120
    for scope, uid in [('other','foreign'), ('demo','old'), ('demo','ride')]:
        assert cli(log,'remember',scope,uid,doc) == 'OK\n'
    cli(log,'archive','demo','old')
    before = log.read_bytes()
    match = cli(log,'search','demo','-',query).strip().split('\t')
    assert match[1] == 'ride' and match[3:5] == ['0', str(points)] and len(match)==8
    request = dict(jsonrpc='2.0', method='tools/call', id=1,
                   params=dict(name='memory_search',arguments=dict(query=query)))
    replies = subprocess.check_output([binary,'--mcp'],env=env,timeout=30,
        input=(json.dumps(request)+'\n')*2, text=True).splitlines()
    assert len(replies) == 2
    for line in replies:
        hits = [json.loads(v['text']) for v in json.loads(line)['result']['content']]
        assert [(h['id'],h['terms'],h['semantic_points']) for h in hits] == [('ride',0,points)]
    assert json.loads(subprocess.check_output([binary,'--embed',doc], text=True,
        env={**env, 'HERMES_HOME': tmp+'/absent','CORTEX_BLOOD_MODEL':model}, timeout=30)) == json.loads(cli('--embed',doc))
    assert json.loads(subprocess.check_output([binary,'--embed',doc],text=True,timeout=30,
        env={**env,'CORTEX_ORT_LIB':override_lib}))==json.loads(cli('--embed',doc))
    # The Python import override must not opt the native event store into
    # loading code. Model-off search still has no shared terms on this pair.
    lexical={**env,'CORTEX_PYDEPS':str(override)}
    del lexical['CORTEX_ORT_LIB']
    off=subprocess.check_output([binary,log,'search','demo','-',query],env=lexical,timeout=30).strip()
    assert off==b'MISS',off
    for key in ('CORTEX_BLOOD_MODEL','CORTEX_ORT_LIB','HERMES_HOME'):
        p = subprocess.run([binary,log,'search','demo','-',query],capture_output=True,
                           env={**env,key:tmp+'/missing'}, timeout=30)
        assert p.returncode == 1 and not p.stdout
    assert log.read_bytes() == before
    print(f'{len(texts)} token sequences and vectors vs Cortex Embedder; CLI + repeated MCP {points} points; isolation and failure checks passed')
