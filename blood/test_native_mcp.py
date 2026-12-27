import asyncio,sys,os,json,tempfile
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
import subprocess
async def exercise(path,write):
    env=dict(CORTEX_BLOOD_SCOPE='lab',CORTEX_BLOOD_LOG=str(path),PATH=str(path.parent),CORTEX_BLOOD_WRITES='yes' if write else 'no')
    params=StdioServerParameters(command=str(Path(__file__).resolve().with_name('cortex-bin')),args=['--mcp'],env=env)
    async with stdio_client(params) as (r,w), ClientSession(r,w) as session:
        await session.initialize(); tools={t.name for t in (await session.list_tools()).tools}
        assert tools=={'memory_search','memory_neighbors','memory_evidence'}|({'memory_change'} if write else set())
        async def call(name,**kwargs):
            res=await session.call_tool(name,kwargs);assert not res.is_error,res.content
            return [json.loads(c.text) for c in res.content] if name!='memory_change' else None
        if write:
            await call('memory_change',operation='remember',uid='ride',value='My automobile requires gasoline.')
            await call('memory_change',operation='remember',uid='todo',value='Visit the station tomorrow.')
            await call('memory_change',operation='link',uid='ride',value='todo')
        hits=await call('memory_search',query='automobile gasoline');print('MCP',write,hits)
        assert hits[0]['id']=='ride' and hits[0]['terms']==2 and hits[0]['semantic_points']==0
        assert hits[1]['via']=='ride' and len(hits)==2
        assert (await call('memory_neighbors',uid='todo'))[0]['id']=='ride'
        err=await session.call_tool('memory_search',{'query':'x\nactive\tother\t-\t-'})
        assert err.is_error
with tempfile.TemporaryDirectory() as d:
    path=Path(d)/'fixture.log';subprocess.check_call(['./cortex-bin',path,'remember','other','foreign','automobile gasoline'])
    asyncio.run(exercise(path,True));asyncio.run(exercise(path,False))
    print('MCP write/read-only restart, native lexical + graph, isolation: PASS')