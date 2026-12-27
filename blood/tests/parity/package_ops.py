"""Isolated offline packaging and deployment drift contracts (P-OPS-01/02)."""
import hashlib
import json
import shlex
import shutil
import subprocess
import tempfile
from pathlib import Path

from reader import ROOT, isolate

INSTALLER = ROOT / 'packaging' / 'install_local.sh'
CHECKER = ROOT / 'packaging' / 'deploy_check.sh'
TEMPLATE_FILES = (
    ROOT / 'packaging' / 'cortex-status.service.in',
    ROOT / 'packaging' / 'cortex-status.timer',
)
SCRIPT_FILES = (INSTALLER, CHECKER, *TEMPLATE_FILES)
EXPECTED_NAMES = {'cortex-bin', 'cortex-status.service', 'cortex-status.timer', 'MANIFEST.sha256'}
SENTINEL = 'A synthetic violet lantern marks the disposable packaging store.'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_root(base, name):
    root = Path(base) / name
    root.mkdir()
    root.chmod(0o700)
    marker = root / '.cortex-test-root'
    marker.write_text('synthetic disposable root\n', encoding='utf-8')
    marker.chmod(0o600)
    return root


def snapshot_outside(root):
    entries = {}
    for path in sorted(Path(root).rglob('*')):
        if path.is_dir():
            continue
        relative = path.relative_to(root).as_posix()
        if relative == 'package' or relative.startswith('package/'):
            continue
        if relative in ('cortex.db-wal', 'cortex.db-shm'):
            continue
        entries[relative] = path.read_bytes()
    return entries


def package_state(root):
    package = Path(root) / 'package'
    state = {}
    for path in sorted(package.iterdir()):
        assert path.is_file() and not path.is_symlink(), path
        state[path.name] = (digest(path), path.stat().st_mode & 0o777)
    return state


def run_script(script, root, env, expect_zero=True):
    proc = subprocess.run(
        ['/bin/sh', str(script), str(root)],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    if expect_zero:
        assert proc.returncode == 0, (script.name, proc.returncode, proc.stdout, proc.stderr)
        assert 'PASS' in proc.stdout, (script.name, proc.stdout, proc.stderr)
    else:
        assert proc.returncode != 0, (script.name, proc.stdout, proc.stderr)
        assert 'PASS' not in proc.stdout, (script.name, proc.stdout)
    return proc


with tempfile.TemporaryDirectory() as tmp_name:
    tmp = Path(tmp_name)
    Store = isolate(str(tmp))

    # A command-only PATH proves the packaging glue needs no Python runtime and
    # cannot call systemctl or another service manager.
    tool_dir = tmp / 'bin'
    tool_dir.mkdir(mode=0o700)
    for name in ('dirname', 'id', 'awk', 'stat', 'sha256sum', 'wc', 'sed', 'cp',
                 'chmod', 'mktemp', 'mv', 'rm', 'mkdir', 'grep', 'cmp'):
        found = shutil.which(name)
        assert found, name
        (tool_dir / name).symlink_to(found)
    home = tmp / 'home'
    home.mkdir(mode=0o700)
    scratch = tmp / 'scratch'
    scratch.mkdir(mode=0o700)
    env = {
        'HOME': str(home),
        'PATH': str(tool_dir),
        'TMPDIR': str(scratch),
    }
    for path in SCRIPT_FILES:
        assert 'python' not in path.read_text(encoding='utf-8').lower(), path

    # Main disposable root: synthetic SQLite store, config and data outside package.
    root = make_root(tmp, 'root')
    db = root / 'cortex.db'
    store = Store(db)
    try:
        memory_id, created = store.add_memory(
            SENTINEL, source_type='benchmark', source_category='TOOL_VERIFIED', storage_policy='explicit')
        assert created and memory_id
    finally:
        store.close()
    db.chmod(0o600)
    (root / 'config.toml').write_text('[cortex]\nretention = "keep"\n', encoding='utf-8')
    (root / 'data').mkdir(mode=0o700)
    (root / 'data' / 'state.txt').write_text('synthetic data outside package\n', encoding='utf-8')
    before = snapshot_outside(root)
    db_before = digest(db)

    run_script(INSTALLER, root, env)
    assert snapshot_outside(root) == before
    assert digest(db) == db_before
    assert set(package_state(root)) == EXPECTED_NAMES
    assert (root / 'package' / 'cortex-bin').stat().st_mode & 0o777 == 0o755
    for name in ('cortex-status.service', 'cortex-status.timer', 'MANIFEST.sha256'):
        assert (root / 'package' / name).stat().st_mode & 0o777 == 0o644

    service = (root / 'package' / 'cortex-status.service').read_text(encoding='utf-8')
    timer = (root / 'package' / 'cortex-status.timer').read_text(encoding='utf-8')
    exec_lines = [line for line in service.splitlines() if line.startswith('ExecStart=')]
    assert len(exec_lines) == 1
    expected_exec = f'ExecStart={root}/package/cortex-bin --db {root}/cortex.db status --json'
    assert exec_lines[0] == expected_exec
    assert f'Unit=cortex-status.service' in timer.splitlines()
    assert '@@ROOT@@' not in service and '@@ROOT@@' not in timer
    manifest = (root / 'package' / 'MANIFEST.sha256').read_text(encoding='utf-8').splitlines()
    assert manifest[0] == '# cortex offline package manifest v1'
    assert len(manifest) == 4
    listed = {}
    for line in manifest[1:]:
        checksum, name = line.split('  ', 1)
        listed[name] = checksum
    assert set(listed) == EXPECTED_NAMES - {'MANIFEST.sha256'}
    for name, checksum in listed.items():
        assert checksum == digest(root / 'package' / name)

    # Exercise the actual installed binary through the service ExecStart command.
    status_args = shlex.split(exec_lines[0].split('=', 1)[1])
    assert status_args[0] == str(root / 'package' / 'cortex-bin')
    assert status_args[1:] == ['--db', str(root / 'cortex.db'), 'status', '--json']
    status = subprocess.run(
        status_args,
        env={'HOME': str(home), 'PATH': ''},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert status.returncode == 0, (status.returncode, status.stdout, status.stderr)
    status_doc = json.loads(status.stdout)
    assert status_doc['schema_version'] == 1
    assert status_doc['memories']['active'] == 1
    assert status_doc['health']['readable'] is True
    assert snapshot_outside(root) == before
    assert digest(db) == db_before

    run_script(CHECKER, root, env)
    first_state = package_state(root)
    first_manifest = (root / 'package' / 'MANIFEST.sha256').read_bytes()

    # Repeated install is idempotent and preserves all config/data outside package.
    run_script(INSTALLER, root, env)
    assert package_state(root) == first_state
    assert (root / 'package' / 'MANIFEST.sha256').read_bytes() == first_manifest
    assert snapshot_outside(root) == before
    assert digest(db) == db_before
    run_script(CHECKER, root, env)
    print('P-OPS-01 isolated install, repeated install, status command and data preservation passed')

    # Changed candidate: new binary and changed service template, in place.
    candidate = tmp / 'candidate2'
    shutil.copytree(ROOT / 'packaging', candidate / 'packaging')
    original_binary = (ROOT / 'cortex-bin').read_bytes()
    changed_binary = original_binary + b'\n# synthetic added function marker\n'
    (candidate / 'cortex-bin').write_bytes(changed_binary)
    (candidate / 'cortex-bin').chmod(0o755)
    changed_service = candidate / 'packaging' / 'cortex-status.service.in'
    changed_service.write_text(
        changed_service.read_text(encoding='utf-8').replace(
            'Description=Cortex status snapshot',
            'Description=Cortex status snapshot candidate 2',
        ),
        encoding='utf-8',
    )
    run_script(candidate / 'packaging' / 'install_local.sh', root, env)
    upgraded_state = package_state(root)
    assert upgraded_state['cortex-bin'][0] == hashlib.sha256(changed_binary).hexdigest()
    assert upgraded_state != first_state
    assert 'candidate 2' in (root / 'package' / 'cortex-status.service').read_text(encoding='utf-8')
    assert snapshot_outside(root) == before
    assert digest(db) == db_before
    run_script(candidate / 'packaging' / 'deploy_check.sh', root, env)
    status = subprocess.run(
        status_args,
        env={'HOME': str(home), 'PATH': ''},
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert status.returncode == 0 and json.loads(status.stdout)['memories']['active'] == 1
    drift = run_script(CHECKER, root, env, expect_zero=False)
    assert 'DRIFT' in drift.stderr, drift.stderr

    # Upgrading back to the original candidate is also permitted and verified.
    run_script(INSTALLER, root, env)
    assert package_state(root)['cortex-bin'][0] == digest(ROOT / 'cortex-bin')
    assert snapshot_outside(root) == before
    assert digest(db) == db_before
    run_script(CHECKER, root, env)
    print('P-OPS-02 static absolute unit/timer paths, changed-candidate upgrade and drift detection passed')

    # Missing marker negative.
    no_marker = tmp / 'no-marker'
    no_marker.mkdir(mode=0o700)
    missing = run_script(INSTALLER, no_marker, env, expect_zero=False)
    assert 'marker' in missing.stderr
    assert not (no_marker / 'package').exists()
    run_script(CHECKER, no_marker, env, expect_zero=False)

    # Unsafe modes, relative arguments and symlinked roots are refused.
    bad_mode = make_root(tmp, 'bad-mode')
    bad_mode.chmod(0o755)
    run_script(INSTALLER, bad_mode, env, expect_zero=False)
    assert not (bad_mode / 'package').exists()

    for args in (['relative/root'], []):
        proc = subprocess.run(
            ['/bin/sh', str(INSTALLER), *args],
            cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=10)
        assert proc.returncode != 0 and 'PASS' not in proc.stdout

    real_root = make_root(tmp, 'real-root')
    linked_root = tmp / 'linked-root'
    linked_root.symlink_to(real_root)
    run_script(INSTALLER, linked_root, env, expect_zero=False)
    assert not (real_root / 'package').exists()

    # A marked root supplied as the process HOME is still refused.
    fake_home = make_root(tmp, 'fake-home')
    run_script(INSTALLER, fake_home, {**env, 'HOME': str(fake_home)}, expect_zero=False)
    assert not (fake_home / 'package').exists()
    passwd_home = subprocess.run(
        ['/bin/sh', str(INSTALLER), '/root'],
        cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=10)
    assert passwd_home.returncode != 0 and 'PASS' not in passwd_home.stdout
    assert 'real home' in passwd_home.stderr, passwd_home.stderr

    # Symlinked package directory and unmanaged package contents are refused.
    package_link_root = make_root(tmp, 'package-link-root')
    elsewhere = tmp / 'elsewhere'
    elsewhere.mkdir(mode=0o700)
    (package_link_root / 'package').symlink_to(elsewhere)
    run_script(INSTALLER, package_link_root, env, expect_zero=False)
    assert not list(elsewhere.iterdir())

    unmanaged = make_root(tmp, 'unmanaged-root')
    (unmanaged / 'package').mkdir(mode=0o755)
    (unmanaged / 'package' / 'stray.txt').write_text('not managed\n', encoding='utf-8')
    run_script(INSTALLER, unmanaged, env, expect_zero=False)
    assert (unmanaged / 'package' / 'stray.txt').read_text(encoding='utf-8') == 'not managed\n'
    print('P-OPS-01/02 missing marker, unsafe path, real home and unmanaged negatives passed')

    # Extra installed file and tampered binary: deploy check and upgrade both fail.
    extra_root = make_root(tmp, 'extra-root')
    run_script(INSTALLER, extra_root, env)
    stable_state = package_state(extra_root)
    extra = extra_root / 'package' / 'live_only_feature.py'
    extra.write_text('def live_only_function():\n    return True\n', encoding='utf-8')
    proc = run_script(CHECKER, extra_root, env, expect_zero=False)
    assert 'DRIFT' in proc.stderr and 'live_only_feature.py' in proc.stderr, proc.stderr
    proc = run_script(INSTALLER, extra_root, env, expect_zero=False)
    assert 'unmanaged' in proc.stderr, proc.stderr
    assert extra.exists()
    assert {k: v for k, v in package_state(extra_root).items() if k != 'live_only_feature.py'} == stable_state
    extra.unlink()
    run_script(CHECKER, extra_root, env)

    tampered_root = make_root(tmp, 'tampered-root')
    run_script(INSTALLER, tampered_root, env)
    binary = tampered_root / 'package' / 'cortex-bin'
    binary.write_bytes(binary.read_bytes() + b'\n# synthetic added function\n')
    proc = run_script(CHECKER, tampered_root, env, expect_zero=False)
    assert 'modified binary' in proc.stderr, proc.stderr
    proc = run_script(INSTALLER, tampered_root, env, expect_zero=False)
    assert 'drift' in proc.stderr, proc.stderr

    # A symlinked installed file is rejected without touching its target.
    link_file_root = make_root(tmp, 'link-file-root')
    run_script(INSTALLER, link_file_root, env)
    target = tmp / 'timer-target'
    target.write_text('[Timer]\nUnit=other.service\n', encoding='utf-8')
    installed_timer = link_file_root / 'package' / 'cortex-status.timer'
    installed_timer.unlink()
    installed_timer.symlink_to(target)
    proc = run_script(CHECKER, link_file_root, env, expect_zero=False)
    assert 'symlink' in proc.stderr, proc.stderr
    run_script(INSTALLER, link_file_root, env, expect_zero=False)
    assert target.read_text(encoding='utf-8') == '[Timer]\nUnit=other.service\n'

    # A modified installed template is drift for both tools.
    template_root = make_root(tmp, 'template-root')
    run_script(INSTALLER, template_root, env)
    service_path = template_root / 'package' / 'cortex-status.service'
    service_path.write_text(
        service_path.read_text(encoding='utf-8') + '# synthetic live-only unit edit\n',
        encoding='utf-8',
    )
    proc = run_script(CHECKER, template_root, env, expect_zero=False)
    assert 'modified file' in proc.stderr, proc.stderr
    proc = run_script(INSTALLER, template_root, env, expect_zero=False)
    assert 'drift' in proc.stderr, proc.stderr
    print('P-OPS-02 extra file, modified binary, symlink and template drift negatives passed')

print('PASS P-OPS-01 and P-OPS-02 isolated offline packaging contracts')
