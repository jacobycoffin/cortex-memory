"""Characterize the pinned public write boundary. Never print sample content."""
import importlib
import json
from pathlib import Path
import tempfile
from schema import isolate

with tempfile.TemporaryDirectory() as tmp:
    isolate(tmp)
    server = importlib.import_module('_cortex_bench_src.mcp_server')
    service = server.CortexService(Path(tmp),warm=False)
    assert service.db_path.resolve() == Path(tmp).resolve()/'test.db'
    try:
        conn = service.store._conn
        sample = 'sk' + '-' + 'x'*32
        for source in ('user','agent','bare'):
            text = f'The synthetic {source} lamp has a spare key: ' + sample
            if source == 'bare':
                text = sample
            response = server._call_tool(service, 'remember', dict(content=text, source='agent' if source == 'bare' else source))
            uid = response.get('id')
            assert sample not in json.dumps(response)
            projection = {'source':source,'created':response.get('created'),'state':response.get('state'),
                          'quarantined_flag':response.get('quarantined')}
            for table,col in [('memories','id'),('memory_fts','memory_id'),('memory_versions','memory_id')]:
                rows = list(conn.execute(f'SELECT * FROM {table} WHERE {col}=?',(uid,)))
                assert all(sample not in repr(tuple(row)) for row in rows)
                projection[table] = len(rows)
            assert projection['created'] and projection['state'] == 'active'
            assert all(projection[k] == 1 for k in ('memories','memory_fts','memory_versions'))
            print(json.dumps(projection,sort_keys=True))
    finally:
        service.close()