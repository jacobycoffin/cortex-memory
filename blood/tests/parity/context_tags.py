"""No scope mutation or inference: compare fixture reports and compatibility only."""
from reader import Path, tempfile, isolate, read, json, add, subprocess
import sys,os

with tempfile.TemporaryDirectory() as tmp:
    db=Path(tmp)/'scope.db'
    s=isolate(tmp)(db)
    db.chmod(0o600)
    c=s._conn
    from _cortex_bench_src import context_tags as ct,scope_capture as sc
    def script(name):
        env=dict(HOME=tmp,HERMES_HOME=tmp,CORTEX_HOME=tmp,CORTEX_LIVE_DISCOVERY='0',CORTEX_SEMANTIC_WEIGHT='0',PATH='')
        return subprocess.check_output([sys.executable,'-B',Path(os.environ['CORTEX_SRC'])/'scripts'/name,'--db',db],env=env,text=True,timeout=8).strip()
    def reports():
        before=c.serialize()
        summary,=read(db,'scope-coverage')
        tags,=read(db,'context-tags')
        assert before==c.serialize()
        want=sc.report(s);want.pop('lexicon')
        assert summary==want,(summary,want)
        assert tags==ct.report(s),(tags,ct.report(s))
        assert script('scope_capture.py')==f"{summary['memories']} memories: {summary['global']} global ({summary['global_share'] * 100:.1f}%), who {summary['who']}, where {summary['where']}, when {summary['when']}"
        assert script('context_tags.py')==f"{tags['sampled']} active memories sampled: project {tags['scoped']['project']}, who {tags['scoped']['who']}, where {tags['scoped']['where']}, when {tags['scoped']['when']}, unscoped {tags['unscoped']} ({tags['coverage']:.1%} coverage)"
    reports()
    scopes=[{},dict(project='Orchid',who=['atlas'],where=['north'],when='winter'),dict(active_project='Red'),dict(where=['dock','north'],who=['river']),dict(when='summer'),dict(who=[],where=[])]
    count=0
    for i,scope in enumerate(scopes):
        mid=add(s,f'The workshop cabinet holds lens type {i}.')
        with c:c.execute('update memories set scope_json=? where id=?',(json.dumps(scope),mid))
        t=ct.tags_for(s,mid)
        for ctx in [ct.context(),ct.context(who=['ATLAS','river']),ct.context(where=['dock']),ct.context(when='winter'),ct.context(kind='semantic'),ct.context(project='red',where=['west'],who=['river']),ct.context(project='orchid',where=['NoRth'],kind='other',when='summer')]:
            result,=read(db,'context-fit',json.dumps([t.as_dict(),ctx.as_dict()]))
            want=ct.compatibility(t,ctx).as_dict()
            assert result=={k:want[k] for k in ('boost','multiplier','matched','penalised','ignored')},(t,ctx,result,want)
            count+=1
    reports()
    with c:c.execute("update memories set state='archived' where id=?",(mid,))
    reports()
    s.close()
    print(count,'paired compatibility projections, caps, tuple intersection, both coverage scripts and archive passed')
