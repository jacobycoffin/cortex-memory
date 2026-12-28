"""Authenticated loopback only; browser profile and both stores are disposable."""
import http.client, os, secrets, shutil, socket, sys
from reader import ROOT, Path, isolate, tempfile, subprocess, json, add


def request(route, code, payload=None, auth=True, origin=None, extra=None):
    headers = {'Content-Type':'application/json'}
    if auth: headers['Authorization']='Bearer '+token
    if extra: headers.update(extra)
    if payload is not None or origin: headers['Origin']=origin or url
    con=http.client.HTTPConnection('127.0.0.1',port,timeout=6)
    body=json.dumps(payload) if payload is not None else None
    con.request('POST' if body else 'GET',route,body,headers)
    res=con.getresponse()
    text=res.read().decode()
    if route in ('/','/viewer.js'):
        assert res.getheader('Content-Type').startswith('text/html' if route=='/' else 'text/javascript')
        assert token not in text and 'lantern' not in text
    assert res.status==code,(route,res.status,code)
    assert res.getheader('Cache-Control')=='no-store'
    assert "frame-ancestors 'none'" in res.getheader('Content-Security-Policy')
    if code!=200 or route in ('/','/viewer.js'):
        assert 'lantern' not in text and token not in text
        return
    return json.loads(text)


def browser(password=None):
    from websockets.sync.client import connect
    import time
    folder=Path(tmp)/('browser-auth' if password else 'browser')
    executable=shutil.which('google-chrome') or '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
    chrome=subprocess.Popen([str(Path(executable).resolve()),'--headless','--use-mock-keychain','--password-store=basic','--disable-gpu',
        '--disable-background-networking','--disable-sync','--disable-extensions','--no-first-run',
        '--no-proxy-server','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1',
        '--remote-debugging-port=0','--user-data-dir='+str(folder),url+'/'],
        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,env={'PATH':os.defpath,'HOME':tmp,'TMPDIR':os.environ['TMPDIR']})
    try:
        info=folder/'DevToolsActivePort'
        # Chromium creates DevToolsActivePort before filling it or registering the tab.
        for _ in range(400):
            if chrome.poll() is not None: raise RuntimeError('Chrome exited at startup')
            try:
                endpoint=info.read_text().splitlines()
                if len(endpoint)>=2 and endpoint[0].isdigit():
                    debug=http.client.HTTPConnection('127.0.0.1',int(endpoint[0]),timeout=2)
                    debug.request('GET','/json/list')
                    tab=next((t for t in json.load(debug.getresponse()) if t['type']=='page'),None)
                    if tab: break
            except (OSError,http.client.HTTPException):
                pass
            time.sleep(.05)
        else: raise AssertionError('Chrome did not expose a ready page')
        with connect(tab['webSocketDebuggerUrl'],proxy=None) as ws:
            def send(method,**params):
                ws.send(json.dumps(dict(id=1,method=method,params=params)))
                while True:
                    response=json.loads(ws.recv(timeout=25))
                    if 'id' in response: return response['result']
            def js(expr):
                return send('Runtime.evaluate',expression=expr,returnByValue=True)['result'].get('value')
            def wait(expr):
                for _ in range(400):
                    if js(expr): return
                    time.sleep(.04)
                raise AssertionError((expr,js('document.body.innerText')))
            wait('document.readyState==="complete" && !!document.querySelector("#key")')
            if password:
                js('el("user").value="viewer";el("key").value='+json.dumps(password)+';el("unlock").requestSubmit()')
                wait('!main.hidden')
                js('el("mobile").click()')
                wait('location.pathname==="/phone" && !!document.querySelector("#out a")')
                js('document.querySelector("#out a").click()')
                wait('document.getElementById("sheet-prov").textContent.includes("confidence")')
                js('document.getElementById("sheet-close").click();document.querySelector("[data-view=timeline]").click()')
                wait('!!document.querySelector(".day")')
                js('document.querySelector("a[href=\'/\']").click()')
                wait('location.pathname==="/" && !document.querySelector("main").hidden')
                js('el("pulse").click()')
                wait('location.pathname==="/pulse" && !!document.getElementById("pulse-memories") && !document.getElementById("status").hidden')
                js('location.assign("/")')
                wait('location.pathname==="/" && !document.querySelector("main").hidden')
                js('el("lock").click()')
                wait('main.hidden && !el("unlock").hidden')
                print('Chrome cookie sign-in, phone sheet, timeline, pulse and lock passed')
                return
            js('document.querySelector("#key").value='+json.dumps(token)+';document.querySelector("#unlock").requestSubmit()')
            wait('document.querySelector("#summary").innerText==="3 memories · 2 links"')
            send('Emulation.setDeviceMetricsOverride',width=390,height=844,deviceScaleFactor=1,mobile=False)
            js('el("recent").click()')
            wait('!!el("recentTotal")')
            # Execute just the pinned row/list renderers on the real Python
            # projection, in a detached element. No network or cookie session.
            ref=(Path(os.environ['CORTEX_SRC'])/'phone.html').read_text()
            render=ref[ref.index('  const row ='):ref.index('  const load =')]
            source="(() => {const out=document.createElement('div'),foot=document.createElement('div');"+render
            source+="draw("+json.dumps(recent)+");return [foot.textContent,Array.from(out.querySelectorAll('a'),a=>[a.lastChild.textContent,a.firstChild.textContent])];})()"
            assert js(source)==js('[el("recentTotal").textContent,Array.from(rows.querySelectorAll("button"),b=>[b.firstChild.textContent,b.lastChild.textContent])]')
            assert js('!rows.querySelector("b") && document.documentElement.scrollWidth<=innerWidth && Array.from(rows.querySelectorAll("button")).every(b=>b.getBoundingClientRect().height>=44)')
            js('rows.querySelector("button").click()')
            assert js('!!rows.querySelector("article") && !rows.querySelector("b")')
            js('rows.querySelector("button").click()')
            wait('!!el("recentTotal")')
            js('el("history").click();el("period").querySelectorAll("input")[2].value="Beacon";el("period").requestSubmit()')
            wait('el("historyRows").innerText.includes("Entity timeline")')
            assert js('el("historyRows").querySelectorAll("article").length')==8
            for width in (390,1200):
                send('Emulation.setDeviceMetricsOverride',width=width,height=844,deviceScaleFactor=1,mobile=False)
                assert js('document.documentElement.scrollWidth<=innerWidth')
            assert 'lantern' in js('el("historyRows").innerText')
            js('el("health").click()')
            assert 'Library · 3 records' in js('rows.innerText')
            js('el("timeline").click()')
            assert 'Checked <b>lamp</b>' in js('rows.innerText') and not js('!!rows.querySelector("b")')
            js('rows.querySelector("button").click()')
            assert '2 linked' in js('rows.innerText')
            js('rows.querySelector("button").click()')
            assert 'recent decisions' in js('rows.innerText')
            for width in (390,1200):
                send('Emulation.setDeviceMetricsOverride',width=width,height=844,deviceScaleFactor=1,mobile=False)
                assert js('document.documentElement.scrollWidth<=innerWidth')
            js('el("query").value="lantern";el("search").requestSubmit()')
            assert js('rows.querySelectorAll("button").length')==1
            js('rows.querySelector("button").click()')
            assert '2 linked' in js('rows.innerText')
            js('rows.querySelectorAll("button")[1].click()')
            assert '1 linked' in js('rows.innerText')
            js('rows.querySelector("button").click()')
            assert '2 linked' in js('rows.innerText')
            send('Emulation.setEmulatedMedia',features=[dict(name='prefers-reduced-motion',value='reduce')])
            js('el("brain").click()')
            wait('!!el("brainMap")')
            assert 'No recorded recall trace' in js('rows.innerText')
            assert 'Resume motion' in js('rows.innerText')
            assert 'lantern' not in js('rows.innerText')
            js('el("brainQuery").value="lantern";el("brainQuery").dispatchEvent(new Event("input"))')
            assert js('el("brainHits").children.length')==1
            js('Array.from(rows.querySelectorAll("button")).find(b=>b.textContent==="Show text").click()')
            assert 'lantern' in js('el("brainInfo").innerText')
            js('Array.from(rows.querySelectorAll("button")).find(b=>b.textContent==="+").click()')
            assert js('el("brainMap").getContext("2d").getTransform().a')>2
            js('el("brainInfo").querySelector("button").click()')
            wait('el("brainInfo").innerText.includes("confidence")')
            assert js('!rows.querySelector("b")')
            for width in (390,1200):
                send('Emulation.setDeviceMetricsOverride',width=width,height=844,deviceScaleFactor=1,mobile=False)
                assert js('document.documentElement.scrollWidth<=innerWidth')
            js('el("lock").click()')
            assert 'lantern' not in js('document.body.textContent')
            print('Chrome unlock, history, reports, decisions, count, filter, link, back, lock, 390 and 1200px widths passed')
    finally:
        chrome.terminate(); chrome.wait(timeout=8)


with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    db=Path(tmp).resolve()/'viewer.db'
    store=Store(db);db.chmod(0o600)
    binary=ROOT/'cortex-bin'
    token=secrets.token_hex(32)
    env={'PATH':'','HOME':tmp,'CORTEX_VIEW_TOKEN':token}
    for enabled in (False,True):
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        url='http://127.0.0.1:'+str(port)
        cmd=[binary,'--db',db,'dashboard','--port',str(port),'--no-open']
        if enabled: cmd.append('--allow-review')
        server=subprocess.Popen(cmd,env=env,text=True,stdout=-1)
        try:
            assert server.stdout.readline().strip()==url+'/'
            route='/api/snapshot'
            request('/',200,auth=False)
            request('/viewer.js',200,auth=False)
            request('/api/pulse',401,auth=False)
            pulse=request('/api/pulse',200)
            assert pulse['schema_version']==1 and len(pulse['buckets'])==240
            if not enabled:
                assert pulse['note']=='the store is empty'
                assert pulse['status']['last_dream']['state']=='not run yet'
                assert pulse['status']['recalled_7d'] is None
            request('/health',401,auth=False)
            assert request('/health',200)['store_schema']==34
            request(route,401,auth=False)
            request(route,401,extra={'Authorization':'Bearer '+secrets.token_hex(32)})
            request(route,403,extra={'Host':'foreign.invalid'})
            request(route,403,extra={'Forwarded':'for=192.0.2.1'})
            request('/api/trace',401,auth=False)
            request('/api/trace',404)
            request(route,403,origin='https://private.invalid')
            request(route,403,origin='https://invalid.example')
            if not enabled:
                assert not request(route,200)['memories']
                a,b,c=[add(store,t) for t in ('A violet lantern by the door.','The wick is in a glass jar.','A brass handle <b>not markup</b>.')]
                store._conn.execute("update memories set entities_json=? where id in (?,?)",(json.dumps(['Beacon']),a,b));store._conn.commit()
                for other in (b,c): assert store.add_edge(a,other,'related',evidence_type='manual',explanation='fixture')
            request('/api/memory?id='+a,401,auth=False)
            if not enabled: request('/api/memory?id='+a,403)
            if not enabled:
                store._conn.execute("insert into lifecycle_events(memory_id,from_state,to_state,reason,created_at) values(?,'cold','active','Checked <b>lamp</b>','2099-01-01')",(a,))
                store._conn.commit()
            from _cortex_bench_src import phone_surface
            request('/api/phone',401,auth=False)
            request('/api/phone',403,origin='https://invalid.example')
            if not enabled:
                assert phone_surface.recent(store)['total']==3
                assert request('/api/phone',200)['total']==0
                with store._conn:
                    store._conn.execute("UPDATE memories SET approval_state='operator_approved'")
            assert request('/api/memory?id='+a,200)==store.explain(a)
            recent=phone_surface.recent(store)
            from _cortex_bench_src import voice_summary, watch_surface
            for suffix,kwargs in [('view=list',{}),('view=search&query=violet+light',{'query':'violet light'}),
                                  ('view=timeline&limit=2',{'limit':2}),('view=detail&memory_id='+a,{'memory_id':a}),
                                  ('view=sheet&memory_id='+a,{'memory_id':a})]:
                view=suffix.split('&')[0].split('=')[1]
                assert request('/api/phone?'+suffix,200)==phone_surface.payload(store,view,**kwargs),view
            assert request('/api/watch',200)==watch_surface.glance(store).as_dict()
            sample=phone_surface.search(store,'violet')
            assert request('/api/phone?view=voice&query=violet',200)==voice_summary.for_voice(sample['items'])
            assert request('/api/voice',200)['chars']<=280
            request('/api/phone?view=sheet&limit=bad',400)
            request('/api/phone?view=list&view=detail',400)
            observed=request('/api/phone',200)
            for record in recent['items']:
                del record['confidence']
            assert observed==recent,(observed,recent)
            with store._conn:
                store._conn.execute("UPDATE memories SET scope_json=? WHERE id=?",(json.dumps({'channel':'amber'}),a))
            assert phone_surface.recent(store)['total']==3
            scoped=request('/api/phone',200)
            graph=request(route,200)
            assert graph['stats']=={'memories':2,'edges':0}
            assert graph['edges']==[] and {item['id'] for item in graph['memories']}=={b,c}
            assert a not in json.dumps(graph) and 'lantern' not in json.dumps(graph)
            assert not graph['decision_log'] and not graph['pending']
            for endpoint in ('/api/attention-learning','/api/pulse','/health','/api/memory?id='+a,'/api/trace'):
                request(endpoint,403)
            request('/api/history',403,dict(since='1900-01-01',until='2099-01-01',entity='Beacon'))
            assert not request('/api/phone?view=sheet&memory_id='+a,200)['found']
            assert a not in json.dumps(request('/api/phone?view=detail&memory_id='+b,200))
            assert request('/api/phone?view=voice&query=violet',200)['items']==[]
            assert scoped['total']==2 and all(row['id']!=a for row in scoped['items'])
            with store._conn:
                store._conn.execute("UPDATE memories SET scope_json='{}' WHERE id=?",(a,))
            assert request('/api/phone',200)==recent
            with store._conn:
                store._conn.execute("insert into meta(key,value) values('blood_privacy_pause','1')")
            assert request(route,200)['stats']=={'memories':0,'edges':0}
            assert not request('/api/phone',200)['items']
            with store._conn:
                store._conn.execute("delete from meta where key='blood_privacy_pause'")
            expected=store.dashboard_snapshot()
            before=store._conn.execute('pragma data_version').fetchone()[0]
            from _cortex_bench_src import as_of, entity_timeline
            import dataclasses
            period=dict(since='1900-01-01',until='2099-01-01',entity='Beacon')
            request('/api/history',401,period,auth=False)
            request('/api/history',403,period,origin='https://invalid.example')
            request('/api/history',400,{**period,'until':'2025-02-29'})
            request('/api/history',400,{**period,'since':'2100-01-01'})
            historic=request('/api/history',200,period)
            assert historic['believed']==[x.as_dict() for x in as_of.believed(store,period['until'])]
            for group in ('learned','retired'):
                assert historic[group]==as_of.changes(store,period['since'],period['until'])[group]
            trail=[dataclasses.asdict(x) for x in entity_timeline.timeline(store,'Beacon')]
            assert len(trail)==2 and historic['timeline']==json.loads(json.dumps(trail,default=lambda x:x.isoformat())),(trail,historic['timeline'])
            got=request(route,200)
            request('/api/attention-learning',401,auth=False)
            assert request('/api/attention-learning',200)==expected['attention_learning']
            for field in ('decision_log','refinery','attention_learning'):
                assert got[field]==expected[field],field
            assert got['stats']=={k:v for k,v in expected['stats'].items() if k not in ('db_bytes','db_path')}
            for group in ('memories','edges'):
                assert len(got[group])==len(expected[group])
                for row,ref in zip(got[group],expected[group]):
                    assert row=={k:ref[k] for k in row},group
            assert before==store._conn.execute('pragma data_version').fetchone()[0]
            apply='/api/review/creation'; preview='/api/review/preview'
            args=dict(proposal_id='brass',action='remember',confirm=False,preview='')
            request(apply,413,{'x':'x'*4100})
            request(apply,401,args,False)
            request(apply,403,args,origin='https://invalid.example')
            request(apply,403,args)
            if not enabled:
                if '--browser' in sys.argv: browser()
                continue
            def stage():
                subprocess.run([binary,'--write-db',db,'stage','brass','The observatory uses a silver astrolabe.'],check=True,env=env)
            stage()
            args.update(preview=request(preview,200,args)['preview'],confirm=True)
            request(apply,409,dict(args,action='reject'))
            stage()
            request(apply,409,args)
            assert len(request(route,200)['pending'])==1
            args.update(preview=request(preview,200,args)['preview'])
            mid=request(apply,200,args)[0]['memory_id']
            assert store.get_memory(mid)['approval_state']=='operator_approved'
            request(apply,409,args)
            assert request(route,200)['pending']==[]
            for i in range(33):
                store.add_memory(f'The station uses marker {i}. '+'Amber '*28,source_type='benchmark',
                    source_category='TOOL_VERIFIED',storage_policy='explicit',approval_state='operator_approved')
            recent=phone_surface.recent(store)
            for record in recent['items']: del record['confidence']
            page=request('/api/phone',200)
            assert page==recent and len(page['items'])==30 and page['more']>0,(page['total'],recent['total'])
            assert len(page['items'][0]['text'])<=140 and page['items'][0]['text'].endswith('…')
            with store._conn:
                store._conn.execute('UPDATE memories SET protected=1 WHERE id=?',(page['items'][0]['id'],))
            assert request('/api/phone',200)['total']==page['total']-1
            request('/api/pulse',403)
            with store._conn:
                store._conn.execute('UPDATE memories SET protected=0 WHERE id=?',(page['items'][0]['id'],))
            request('/api/pulse',200)
        finally:
            server.terminate();server.wait(timeout=5)
    if '--browser' in sys.argv:
        from _cortex_bench_src.dashboard_auth import DashboardAuth
        password=secrets.token_hex(24)
        DashboardAuth(db.parent/'dashboard-auth.json').ensure('viewer',password)
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        url='http://127.0.0.1:'+str(port)
        server=subprocess.Popen([binary,'--db',db,'dashboard','--port',str(port)],env={'HOME':tmp,'PATH':''},text=True,stdout=-1)
        try:
            assert server.stdout.readline().strip()==url+'/'
            browser(password)
        finally:
            server.terminate();server.wait(timeout=5)
    store.close()
    # The same token must never authorize a different database at the old path.
    root=Path(tmp)/'active'
    root.mkdir()
    db=root/'store.db'
    def replace_store(label):
        fresh=Store(db)
        add(fresh,label)
        fresh.close()
        db.chmod(0o600)
    replace_store('Private store one.')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
    url='http://127.0.0.1:'+str(port)
    server=subprocess.Popen([binary,'--db',db,'dashboard','--port',str(port),'--no-open'],env=env,text=True,stdout=-1)
    try:
        assert server.stdout.readline().strip()==url+'/'
        request(route,200)
        db.chmod(0o644)
        request(route,503)
        db.chmod(0o600)
        root.rename(Path(tmp)/'old')
        root.mkdir()
        replace_store('Private store two.')
        request(route,503)
    finally:
        server.terminate()
        server.wait(timeout=5)
    print('snapshot projections, auth, origin, size, stale preview, action change and replay passed')
