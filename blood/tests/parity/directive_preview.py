"""Supplied technical text only, no prompt or memory mutation."""
from lifecycle import fixture,module
from reader import read

with fixture() as (s,db,c):
    voice=module('core_voice')
    before=c.serialize()
    cases=['','   ','The project uses maps','Note: The server runs nightly.',
           '## Vault note: The user prefers green apples.','The user must check the cache first!',
           'One. Two! Three? Four.', 'Check the cache; then warm it; keep the map; drop this.',
           'keep the map, the assistant should be brief.', 'Remember the map, but not the key.',
           'The map '+'remains '*35]
    for verb in ('prefers','like','wants','would like','should','must','needs to'):
        for suffix in ('',' unless the server is offline.',', except during tests.','; other than backups.'):
            cases.append('The user '+verb+' refresh the cache'+suffix)
    for text in cases:
        expected=voice.to_model_voice(text)
        got,=read(db,'directive-preview',text)
        assert got==expected,(text,got,expected)
    for text in ('Path: file.md','Section: Rules - test','unicode é'):
        read(db,'directive-preview',text,reject=True)
    assert before==c.serialize()
    print(len(cases),'directive previews including exceptions, clause and length caps; no injection')
