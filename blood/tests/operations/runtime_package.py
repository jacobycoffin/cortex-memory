"""Exercise the packaged runtime without a profile, service manager or network."""
import configparser
import hashlib
import json
import os
import plistlib
import shlex
import signal
import select
import subprocess
import tempfile
from pathlib import Path

BLOOD = Path(__file__).resolve().parents[2]
SOURCE = BLOOD / 'packaging/runtime.sh'


def run(*cmd, ok=True, stdin=''):
    result = subprocess.run(cmd, env=environment, cwd=home, text=True,
                            input=stdin, capture_output=True, timeout=45)
    assert (result.returncode == 0) == ok, (cmd, result.stdout, result.stderr)
    return result.stdout.strip()


def trial(name):
    path = home / name
    path.mkdir(mode=0o700)
    (path / '.cortex-test-root').write_text('synthetic disposable root\n')
    return path


def templates():
    for name in ('status', 'sleep', 'vault-index', 'auto-judge', 'dashboard', 'serve'):
        base = active / ('cortex-' + name)
        plist = plistlib.loads(base.with_suffix('.plist').read_bytes())
        service = configparser.ConfigParser(interpolation=None)
        service.read(base.with_suffix('.service'))
        argv = shlex.split(service['Service']['ExecStart'])
        assert plist['ProgramArguments'] == argv and plist['Umask'] == 63
        assert argv[:3] == ['/usr/bin/env', '-i', 'PATH=/usr/bin:/bin']
        assert 'CORTEX_AUTO_JUDGE_ENABLED=0' in argv and 'CORTEX_JEV_ENABLED=0' in argv
        assert '--apply' not in argv and '--allow-review' not in argv
        if name in ('dashboard', 'serve'):
            assert plist['RunAtLoad'] and argv[-1] == ('8100' if name == 'dashboard' else '8090')
            run(*argv, ok=False)  # disabled, no listener
            continue
        timer = configparser.ConfigParser()
        timer.read(base.with_suffix('.timer'))
        assert timer['Timer']['Unit'] == base.name + '.service'
        assert timer['Timer'].getboolean('Persistent')
        if name == 'sleep':
            assert plist['StartCalendarInterval'] == {'Hour': 3, 'Minute': 0}
            assert argv[-4:] == ['--mode', 'shadow', '--reflection-token-budget', '0']
        else:
            assert plist['StartInterval'] == (300 if name == 'auto-judge' else 900)
        if name != 'auto-judge':
            run(*argv)
    for file, key in [('hermes.json', 'mcp_servers'), ('headless.json', 'mcpServers')]:
        config = json.loads((active / file).read_text())[key]['cortex_blood']
        requests = [{'jsonrpc': '2.0', 'id': i, 'method': method}
                    for i, method in enumerate(('initialize', 'tools/list'), 1)]
        response = run(config['command'], *config['args'],
                       stdin=''.join(json.dumps(row) + '\n' for row in requests))
        tools = json.loads(response.splitlines()[1])['result']['tools']
        assert {tool['name'] for tool in tools} == {'context_brief', 'stats', 'memory_search'}


def manage(action, *args, ok=True):
    if action in ('preflight', 'install', 'upgrade'):
        return run(SOURCE, action, root, *args, bundle, ok=ok)
    return run(SOURCE, action, root, *args, ok=ok)


def changed_bundle():
    # Packaging-only revision, same real Blood binary.
    license_file = bundle / 'LICENSE'
    license_file.write_text(license_file.read_text() + '\n')
    manifest = bundle / 'SHA256SUMS'
    names = [line.split()[1] for line in manifest.read_text().splitlines()]
    manifest.write_text(''.join(hashlib.sha256((bundle / n).read_bytes()).hexdigest()
                                + '  ' + n + '\n' for n in names))
    return hashlib.sha256(manifest.read_bytes()).hexdigest()


with tempfile.TemporaryDirectory() as tmp:
    home = Path(tmp).resolve()
    os.umask(0o077)
    environment = dict(HOME=str(home), PATH='/usr/bin:/bin', TMPDIR=str(home),
                       CORTEX_BLOOD_WRITES='yes', HERMES_HOME=str(home / 'untouched'))
    root = trial('target')
    build = trial('build')
    active = root / 'current'
    bundle = build / 'bundle'
    pin = run(SOURCE, 'pack', build)
    run(SOURCE, 'pack', home, ok=False)
    trial_script = SOURCE.with_name('trial.sh')
    onboarding = home / 'first-run'
    onboarding.mkdir()
    settings = json.loads(run(trial_script, 'hermes', onboarding, bundle, pin))
    assert settings['mcp_servers']['cortex_blood']['args'][-1] == str(onboarding / 'cortex.db')
    run(trial_script, 'headless', onboarding, bundle, pin, ok=False)
    run(bundle / 'runtime.sh', 'preflight', root, pin)
    manage('preflight', 'a' * 64, ok=False)
    assert json.loads(manage('preflight', pin))['offline_ready']
    assert not active.exists()
    (root / '.runtime-lock').mkdir()
    manage('install', pin, ok=False)
    (root / '.runtime-lock').rmdir()
    manage('install', pin)
    first = os.readlink(active)
    manage('install', pin)
    assert os.readlink(active) == first
    assert not (root / 'cortex.db').exists()
    manage('init')
    manage('init', ok=False)
    (root / 'vault').mkdir()
    (root / 'vault/example.md').write_text('# Violet\nThe violet station has an elaborate green ventilation cabinet.\n')
    templates()
    db = root / 'cortex.db'
    before = db.read_bytes()
    assert not json.loads(manage('dashboard-status'))['enabled']
    manage('dashboard-run', ok=False)
    manage('dashboard-enable')
    token = root / 'view.token'
    assert token.stat().st_mode & 0o777 == 0o600 and len(token.read_bytes()) == 64
    # Start only our own foreground loopback child. No requests to other ports.
    with subprocess.Popen([bundle / 'runtime.sh', 'dashboard-run', root],
                          env=environment, cwd=home, stdout=subprocess.PIPE) as server:
        try:
            assert select.select([server.stdout], [], [], 12)[0]
            assert server.stdout.readline() == b'http://127.0.0.1:8100/\n'
        finally:
            if server.poll() is None:
                server.send_signal(signal.SIGINT)
                server.wait(timeout=5)
    manage('dashboard-startup')
    status = json.loads(manage('dashboard-status'))
    assert status['enabled'] and status['startup_staged'] and status['running'] is None
    links = [p for p in (root / 'launch-home').rglob('*') if p.is_symlink()]
    assert len(links) == 1 and links[0].resolve().is_file()
    manage('dashboard-manual')
    assert not links[0].is_symlink()
    manage('dashboard-disable')
    assert not json.loads(manage('dashboard-status'))['enabled']
    second_pin = changed_bundle()
    manage('upgrade', pin, ok=False)
    manage('install', second_pin, ok=False)
    assert os.readlink(active) == first
    manage('upgrade', second_pin)
    second = os.readlink(active)
    assert first != second
    # Break the stable path only. The staged binary still delegates to Blood.
    binary = bundle / 'cortex-bin'
    binary.unlink()
    binary.write_text('#!/bin/sh\ncase "$0" in */current/*) exit 1;; esac\n'
                      + 'exec "' + str(BLOOD / 'cortex-bin') + '" "$@"\n')
    binary.chmod(0o700)
    broken = changed_bundle()
    manage('upgrade', broken, ok=False)
    assert os.readlink(active) == second
    manage('rollback', first)
    assert os.readlink(active) == first
    extra = active / '.unknown'
    extra.touch()
    manage('uninstall', ok=False)
    extra.unlink()
    template = active / 'hermes.json'
    original = template.read_bytes()
    template.write_bytes(b'{}')
    manage('upgrade', second_pin, ok=False)
    template.write_bytes(original)
    alias = root / 'alias'
    os.link(template, alias)
    manage('verify', ok=False)
    alias.unlink()
    assert json.loads(manage('verify'))['offline_ready']
    manage('uninstall')
    assert not active.is_symlink() and (root / first).is_dir()
    active.symlink_to(home)
    manage('rollback', second, ok=False)
    active.unlink()
    manage('rollback', second)
    assert os.readlink(active) == second and before == db.read_bytes()
    assert not (home / 'untouched').exists()
    print('PASS native trial lifecycle, drift guards, MCP, systemd/launchd and dashboard staging')
