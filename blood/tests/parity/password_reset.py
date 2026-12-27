"""Disposable auth files. Never print or log generated credentials."""
from reader import ROOT, Path, isolate, tempfile, subprocess, json
import stat

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src.dashboard_auth import DashboardAuth
    db=Path(tmp)/'synthetic.db'; Store(db).close();db.chmod(0o600)
    path=db.parent/'dashboard-auth.json'
    auth=DashboardAuth(path)
    def reset(fail=False):
        p=subprocess.run([ROOT/'cortex-bin','--db',db,'dashboard-password','--username','viewer'],
                         env={'HOME':tmp,'PATH':''},capture_output=True,timeout=8)
        assert not p.stderr
        if fail:
            assert p.returncode==2 and not p.stdout
            return
        assert p.returncode==0
        data=json.loads(p.stdout)
        assert data['auth_file']==str(path) and data['must_change_password'] is True and data['username']=='viewer'
        assert stat.S_IMODE(path.stat().st_mode)==0o600
        password=data['temporary_password']
        assert password not in path.read_text() and auth.must_change_password()
        assert auth.verify_password('viewer',password)
        return password
    import io,sys,contextlib,os
    from unittest.mock import patch
    from _cortex_bench_src import cli
    for i,opts in enumerate([[],['--username=alpha','--username','viewer']]):
        controlled={'HOME':tmp,'PATH':'','HERMES_HOME':tmp,'CORTEX_DASHBOARD_USER':'local_viewer'}
        target=Path(tmp)/f'custom-{i}.json'
        args=['--db',str(db),'dashboard-password',*opts,'--auth-file='+str(target)]
        out=io.StringIO()
        with patch.dict(os.environ,controlled,clear=True),patch.object(sys,'argv',['cortex-memory',*args]),contextlib.redirect_stdout(out):
            rc=cli.main()
        expected=json.loads(out.getvalue())
        prior=expected.pop('temporary_password')
        local=DashboardAuth(target)
        assert local.verify_password(expected['username'],prior)
        session=local.issue_session()
        result=subprocess.run([ROOT/'cortex-bin',*args],env=controlled,capture_output=True,timeout=10)
        assert result.returncode==rc==0 and not result.stderr
        got=json.loads(result.stdout)
        fresh=got.pop('temporary_password')
        assert got==expected and prior!=fresh
        assert local.verify_password(got['username'],fresh) and not local.verify_session(session)
        assert local.must_change_password() and stat.S_IMODE(target.stat().st_mode)==0o600
    first=reset();old=auth.issue_session();assert auth.verify_session(old)
    second=reset();assert not auth.verify_session(old) and not auth.verify_password('viewer',first)
    assert first!=second and json.loads(path.read_text())['session_version']==2
    auth.reset(username='viewer');reset()
    assert json.loads(path.read_text())['session_version']==4
    path.unlink();path.symlink_to(db);reset(True)
    path.unlink();path.write_text('{}');path.chmod(0o600);reset(True)
    assert path.read_text()=='{}'
    print('owner-only reset, pinned verifier, session revocation, cross-reset, malformed and symlink refusal passed')
