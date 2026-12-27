"""Reproduce the missing System One oracle. This is not a parity pass."""
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'tests/parity'))
from schema import isolate


def no_transport(event, args):
    if event.startswith('socket.') or event=='urllib.Request':
        raise AssertionError('transport attempted')


with tempfile.TemporaryDirectory() as home:
    src=os.environ['CORTEX_SRC']
    os.environ.clear()
    os.environ.update(CORTEX_SRC=src,PATH=os.defpath,TMPDIR=home)
    sys.addaudithook(no_transport)
    isolate(home)
    from _cortex_bench_src.jev import JevSettings, JevError, systemone_call, pruning_questions
    try:
        systemone_call(JevSettings(),{'content':'The workshop door is blue.'},pruning_questions())
    except JevError as exc:
        if 'unavailable' not in str(exc):
            raise
        print('BLOCKED: pinned System One provider unavailable before transport; no judgment returned')
        raise SystemExit(2)
    raise AssertionError('Unexpected judge response; re-evaluate the offline dependency')
