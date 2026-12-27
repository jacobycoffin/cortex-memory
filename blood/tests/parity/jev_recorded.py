"""One fictional recording. No network. Test-only engine and score snapshot, not default chat."""
from reader import ROOT, isolate, json, subprocess, tempfile
from hashlib import sha256

folder = ROOT / 'tests/parity/fixtures/jev-birchport'
record = (folder / 'exchange.json').read_bytes()
assert sha256(record).hexdigest() == '51b237e6919ddd644c8c64e4379c6ae07cac28ea48f92ab55d7515188df47996'
x = json.loads(record)
raw = (folder / 'original.json').read_bytes()
assert sha256(raw).hexdigest() == x['original_sha256']
assert json.loads(raw) == x['response'] and x['response']['usage']['cost'] == 0
with tempfile.TemporaryDirectory() as home:
    Store = isolate(home)
    from _cortex_bench_src import jev
    assert x['question_version'] == jev.PRUNING_QUESTION_SET_VERSION
    assert x['policy_version'] == jev.PRUNING_POLICY_VERSION
    settings = jev.JevSettings(model=x['request']['model'], api_key_env='UNUSED', endpoint=x['endpoint'])

    def replay(url, key, payload, timeout):
        assert url == x['endpoint'] and payload == x['request'] == json.loads((folder/'request.json').read_bytes())
        return json.loads(raw)

    r = jev.judge_pruning_candidate(settings, x['candidate'], call=replay)
    a = x['response']['answers']
    m = x['candidate']['memory']
    pt = dict(state=m['state'], choice=a['action']['choice'], available=True,
              confidence=a['action']['confidence'], useful=a['still_useful']['noul'],
              foundational=a['foundational']['noul'], harmful=a['harmful']['noul'],
              evidence=bool(m['harmful_count'] or m['false_positive_count']))
    result = subprocess.check_output([ROOT/'cortex-bin', '--policy-grid'], timeout=8,
        input=json.dumps(dict(admission=[], pruning=[pt])).encode(), env={'HOME':home,'PATH':''})
    assert json.loads(result)['pruning'] == [dict(branch=r['action'], confidence=r['confidence'], guard=r['rule'])]
    assert r['action'] == 'cool' and pt['choice'] == 'archive'
    print('PASS recorded synthetic Jev policy: archive -> cool; no model call or mutation')

    import contextlib, io, os, shutil, socket, sys
    from pathlib import Path
    from unittest.mock import patch
    from _cortex_bench_src import cli, cortex_records, relevance_pruning as pruning

    # No production injection flag. Rebuild the same CLI with exactly one
    # substitution at the transport seam, in an isolated source tree.
    path = Path(home)
    src = path/'src'
    src.mkdir()
    if (ROOT/'.native-lib').is_dir(): (src/'.native-lib').symlink_to(ROOT/'.native-lib')
    for ext in ('*.blood', '*.c', '*.h'):
        for file in ROOT.glob(ext):
            if file.is_file(): shutil.copyfile(file, src/file.name)
    entry = src/'mechanics.blood'
    text = entry.read_text()
    seam = 'return shadow_prune(db,label,threshold,"")'
    assert text.count(seam) == 1
    entry.write_text(text.replace(seam, '''let fixture=std.sys.Env.var("TEST_RECORD") ?? ""
        if hex_digest(std.bytes.of_str(fixture),64)!="51b237e6919ddd644c8c64e4379c6ae07cac28ea48f92ab55d7515188df47996" { return "" }
        let digest=hex_digest(std.bytes.of_str(fixture),64)
        if !judge_record(db,false,"jev","pruning",fixture,digest).is_empty() ||
           !judge_record(db,true,"chat","pruning",fixture,digest).is_empty() ||
           !judge_record(db,true,"jev","admission",fixture,digest).is_empty() ||
           !judge_record(db,true,"chat","admission",fixture,digest).is_empty() ||
           !judge_record(db,true,"jev","pruning",fixture,"").is_empty() { return "" }
        return shadow_prune(db,label,threshold,fixture)'''))
    binary = src/'replay'
    subprocess.run(['blood','build','--release','-o','replay'],cwd=src,check=True,timeout=180)
    env = dict(HOME=home,HERMES_HOME=home,CORTEX_HOME=home,PATH='',CORTEX_AUTO_JUDGE_ENABLED='1',
               CORTEX_LIVE_DISCOVERY='0',CORTEX_MODEL_DIR=home+'/missing',CORTEX_SEMANTIC_WEIGHT='0')
    py, bl = path/'python.db', path/'blood.db'
    store, local = Store(py), Store(bl)
    for db in (py,bl): db.chmod(0o600)
    args = ['auto-judge','--prune']
    def native(exe, fixture=None, *flags):
        launch = env.copy()
        if fixture is not None: launch['TEST_RECORD'] = fixture.decode()
        return subprocess.run([exe,'--db',bl,*args,*flags],env=launch,capture_output=True,timeout=10)

    def oracle():
        stream=io.StringIO()
        with patch.dict(os.environ,env,clear=True), patch.object(sys,'argv',['cortex','--db',str(py),*args]), \
                patch.object(socket,'socket',side_effect=AssertionError('network forbidden')), \
                patch.object(pruning,'_post_chat',side_effect=AssertionError('chat fallback')), \
                contextlib.redirect_stdout(stream):
            assert cli.main()==0
        return json.loads(stream.getvalue())

    def compare(want, result):
        assert result.returncode==0, (result.returncode,result.stderr)
        got=json.loads(result.stdout)
        rows=[]
        for obj,conn in ((want,store._conn),(got,local._conn)):
            uid=obj.pop('run_id')
            run,=conn.execute('select * from adaptive_pruning_runs where run_id=?',(uid,))
            run=dict(run)
            assert run.pop('run_id')==uid and run.pop('completed_at') and run.pop('started_at')
            decisions=[]
            for row in conn.execute('select * from adaptive_pruning_decisions where run_id=?',(uid,)):
                d=dict(row)
                assert d.pop('decision_id') and d.pop('created_at') and d.pop('run_id')==uid
                d['score_evidence_json']=json.loads(d['score_evidence_json'])
                assert d['status']=='proposed' and d['applied_at'] is None
                decisions.append(d)
            assert len(decisions)==obj['selected']==obj['judged'] and obj['applied']==0
            rows.append((run,decisions))
        assert want==got,(want,got)
        assert rows[0]==rows[1],rows

    compare(oracle(), native(ROOT/'cortex-bin'))
    for key in ('CORTEX_AUTO_JUDGE_PRUNE_THRESHOLD','CORTEX_AUTO_JUDGE_PRUNE_MAX_PER_RUN'):
        for bad in ('', 'invalid', '1__2'):
            env[key]=bad
            old=[db._conn.serialize() for db in (store,local)]
            try: oracle()
            except ValueError: pass
            else: raise AssertionError(key)
            result=native(ROOT/'cortex-bin')
            assert result.returncode==2 and not result.stdout
            assert old==[db._conn.serialize() for db in (store,local)]
        del env[key]
    for threshold in ('-0.125',' 0.375 ','1.25'):
        env['CORTEX_AUTO_JUDGE_PRUNE_THRESHOLD']=threshold
        compare(oracle(), native(ROOT/'cortex-bin'))
    del env['CORTEX_AUTO_JUDGE_PRUNE_THRESHOLD']
    with patch.object(cortex_records,'uuid') as ids:
        ids.uuid4.return_value=m['id']
        assert store.add_memory(m['content'],source_type='benchmark',source_category='TOOL_VERIFIED',
               storage_policy='explicit',importance=m['importance'],confidence=0.3)[0]==m['id']
    with store._conn as c:
        c.execute("update memories set approval_state='operator_approved', created_at=datetime('now','-8000 days'),updated_at=datetime('now','-8000 days')")
    c.backup(local._conn)
    def unchanged(conn):
        return [[tuple(v) for v in conn.execute('select * from '+name)] for name in
                ('memories','edges','lifecycle_events','memory_versions','memory_recall_memberships')]
    before=unchanged(c)
    assert before==unchanged(local._conn)
    def refuse(exe, data, *flags):
        old=local._conn.serialize()
        proc=native(exe,data,*flags)
        assert proc.returncode and not proc.stdout and old==local._conn.serialize(),proc
    # A configured transport must still refuse without ledger writes.
    env['CORTEX_AUTO_JUDGE_API_KEY_ENV']='SYNTHETIC_UNAVAILABLE'
    refuse(ROOT/'cortex-bin',record)
    del env['CORTEX_AUTO_JUDGE_API_KEY_ENV']
    refuse(binary,record,'--apply-pruning')
    for field in ('request','candidate','response','question_version','policy_version'):
        refuse(binary,json.dumps({**x,field:None}).encode())
    with local._conn as b: b.execute("update memories set used_count=1")
    refuse(binary,record)
    with b:
        b.execute('update memories set used_count=0')
        b.execute("create trigger deny before insert on adaptive_pruning_decisions begin select raise(abort,'deny'); end")
    refuse(binary,record)
    with b: b.execute('drop trigger deny')
    original = pruning.run_adaptive_pruning
    selected = Store.adaptive_pruning_candidates
    def snapshot(self,**opts):
        item,=selected(self,**opts)
        assert all(item['memory'][k]==v for k,v in m.items())
        # The recorded relevance and four-field activity predate this DB.
        # Do not pretend these came from the ordinary store selector.
        assert item['score_evidence']!=x['candidate']['score_evidence']
        return [{**x['candidate'],'memory':item['memory']}]
    def inject(*a,**kw):
        assert kw['apply'] is False and 'engine' not in kw
        return original(*a,**kw,engine='jev',jev_settings=settings,jev_call=replay)
    with patch.object(Store,'adaptive_pruning_candidates',snapshot), patch.object(pruning,'run_adaptive_pruning',inject):
        output=oracle()
    assert output['engine_used']=='jev' and output['actions']['cool']==1
    compare(output,native(binary,record))
    refuse(binary,record)
    assert unchanged(c)==before==unchanged(b)
    store.close();local.close()
    print('PASS enabled empty release CLI; injected Jev CLI shadow report and both ledgers; no apply, tamper, stale, duplicate or failed insert writes')
