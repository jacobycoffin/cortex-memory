"""Replay only the pinned, already recorded generated-fact benchmarks.
No inference, transport, fabricated observations or private task data.
"""
import os,runpy,copy
from reader import ROOT,Path,isolate,json,tempfile,subprocess

with tempfile.TemporaryDirectory() as tmp:
    isolate(tmp)
    source=Path(os.environ['CORTEX_SRC'])
    def script(name):return runpy.run_path(str(source/'scripts'/('benchmark_'+name+'.py')))
    script('recall')
    e2e,aggregate,card,tools=map(script,('e2e','aggregate','social_card','tool_calling'))
    def run(reports,invalid=False):
        proc=subprocess.run([ROOT/'cortex-bin','--paired-reports'],input=json.dumps(reports),capture_output=True,text=True,
            env={'HOME':tmp,'PATH':''},timeout=12)
        if invalid:
            assert proc.returncode==2 and not proc.stdout
            return
        assert proc.returncode==0,proc.stderr
        return json.loads(proc.stdout)
    reports=[]
    for seed in (7,17,27):
        item=json.loads((source/'benchmark-results'/f'cortex-additive-faithful-seed{seed}.json').read_text())
        assert item['seed']==seed and item['paired_queries']==30 and item['corpus_memories']==500
        rows=item['observations']
        ref=e2e['_summarize']([e2e['ModelObservation'](**row) for row in rows],model=item['model'],endpoint='https://offline.invalid',
                              size=item['corpus_memories'],query_count=item['paired_queries'],seed=seed,cortex_mode=item['cortex_mode'],recall_policy='recorded')
        projected={k:item[k] for k in ('schema_version','model','corpus_memories','paired_queries','seed','cortex_mode')}
        projected['observations']=[{k:row[k] for k in ('label','condition','correct','reported_prompt_tokens','agent_ttft_ms','agent_total_ms')} for row in rows]
        checked=[dict(pair_id=x['label'],condition=x['condition']) for x in rows]
        tools['_validate_complete_pairs'](checked)
        for broken in (checked[:-1],checked+[checked[0]],checked[:-1]+[checked[0]]):
            try:tools['_validate_complete_pairs'](broken)
            except ValueError:pass
            else:raise AssertionError('accepted unpaired observations')
            altered=dict(projected,observations=projected['observations'][:len(broken)])
            if len(broken)>len(checked):altered['observations'].append(projected['observations'][0])
            if len(broken)==len(checked):altered['observations'][-1]=projected['observations'][0]
            run([altered],True)
        got=run([projected])
        assert got['total_pairs']==item['paired_queries'] and got['runs']==1
        for arm,key in [('cortex','cortex'),('default_built_in','default')]:
            subset=[row for row in rows if row['condition']==arm]
            assert got[key+'_accuracy']==ref['conditions'][arm]['accuracy']==tools['_mean_bool'](subset,'correct')
            assert got[key+'_prompt_tokens_median']==tools['_median_present'](subset,'reported_prompt_tokens')
        reports.append(item)
    ref=aggregate['aggregate_reports'](reports,samples=250)
    got=run(reports)
    assert got['runs']==ref['runs'] and got['total_pairs']==ref['total_pairs']==90
    for metric,field in [('ttft','ttft'),('total','total')]:
        assert got[field+'_delta']==ref['paired_deltas_cortex_minus_default']['agent_'+metric+'_ms_pooled_median'],got
    svg=card['render_svg'](ref)
    for key in ('cortex_bar','default_bar'):
        assert f'width="{got[key]:.1f}" height="42"' in svg
    assert f"+{got['prompt_change']:.1f}% prompt tokens" in svg
    for field,value in [('corpus_memories',1),('model','not-the-same'),('seed',7),('schema_version',1)]:
        bad=copy.deepcopy(reports)
        bad[-1][field]=value
        run(bad,True)
    bad=copy.deepcopy(reports)
    bad[-1]['observations'].pop()
    run(bad,True)
    run([],True)
    print('90 recorded synthetic pairs, per-run accuracy and prompt medians, pooled deltas and SVG bar widths; pairing and cohort refusals')
