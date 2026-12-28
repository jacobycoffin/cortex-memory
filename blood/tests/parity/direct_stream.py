"""Direct stdio framing against the independent Python serve loop."""
import io
from reader import ROOT, Path, isolate, tempfile, subprocess, json

with tempfile.TemporaryDirectory() as tmp:
    Store=isolate(tmp)
    from _cortex_bench_src import mcp_server
    db=Path(tmp)/'native.db'
    store=Store(db)
    db.chmod(0o600)
    env=dict(HOME=tmp,PATH='',CORTEX_BLOOD_DB=str(db),CORTEX_BLOOD_WRITES='yes')

    def request(i,method,**params):
        return dict(jsonrpc='2.0',id=i,method=method,params=params)

    def native(data):
        p=subprocess.run([ROOT/'cortex-bin','--mcp'],input=data,env=env,text=True,
                         capture_output=True,timeout=12)
        assert p.returncode==0 and not p.stderr, (p.returncode,p.stderr)
        return [json.loads(x) for x in p.stdout.splitlines()]

    batch=[request(1,'initialize'),request(2,'notifications/initialized'),False,None,[],
           request('ping','ping'),request(3,'tools/list'),request(4,'bogus'),
           request(5,'tools/call',name='missing'),request(6,'initialized'),
           request(7,'initialize',protocolVersion='2024-11-05')]
    data=' \r\n{broken\nnull\n[]\n'+json.dumps(batch)+'\r\n'+json.dumps(request(8,'ping'))
    oracle=io.StringIO()
    assert mcp_server.serve(io.StringIO(data),oracle)==0
    expected=[json.loads(x) for x in oracle.getvalue().splitlines()]
    actual=native(data)
    assert actual==expected, [(a,b) for a,b in zip(actual,expected) if a!=b][:1]
    # Invalid trailing syntax must not dispatch a valid write prefix.
    init=request(1,'initialize')
    write=request(2,'tools/call',name='remember',arguments=dict(content='The cedar workshop uses a violet lantern.'))
    malformed=json.dumps([init,write])[:-1]+','
    assert native(malformed)[0]['error']['code']==-32700
    assert not store._conn.execute('select 1 from memories').fetchall()
    query=request(3,'tools/call',name='memory_search',arguments=dict(query='violet lantern'))
    results=native(json.dumps([init,write,query]))
    assert [r['id'] for r in results]==[1,2,3]
    def value(item):
        return json.loads(item['result']['content'][0]['text'])
    assert value(results[2])['results'][0]['id']==value(results[1])['id']
    assert native(json.dumps(query))[0]['error']['code']==-32600
    # Repeated entities merge by folded spelling. A caller-supplied reason
    # stays data, even when it contains quotes and SQL punctuation.
    uid=value(results[1])['id']
    with_service=mcp_server.CortexService(Path(tmp)/'ref',warm=False)
    for names in (['Zebra','Alder','alder'],['Rock','Alder']):
        write['params']['arguments']['entities']=names
        expected=with_service.remember(**write['params']['arguments'])
        assert value(native(json.dumps([init,write]))[1])['id']==uid
        def metadata(conn):
            row=conn.execute('select entities_json, metadata_completeness from memories').fetchone()
            posting=conn.execute('select term_type,term_value from memory_context_terms order by 1,2')
            return json.loads(row[0]),row[1],list(map(tuple,posting))
        assert metadata(store._conn)==metadata(with_service.store._conn)
    reason="The operator's archive request ('winter')."
    forget=request(3,'tools/call',name='forget',arguments=dict(id=uid,reason=reason))
    assert value(native(json.dumps([init,forget]))[1])['archived']
    with_service.forget(expected['id'],reason)
    for table in ('lifecycle_events','memory_versions'):
        sql='select reason from '+table+' order by rowid'
        assert list(map(tuple,store._conn.execute(sql)))==list(map(tuple,with_service.store._conn.execute(sql)))
    with_service.close()
    store.close()
    print('Direct stdio framing, ordered writes, negotiation, method and tool errors passed')
