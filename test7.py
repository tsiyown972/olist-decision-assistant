import task7 as t,tempfile,json
from pathlib import Path
with tempfile.TemporaryDirectory(dir=t.base) as tmp:
    t.folder=Path(tmp)
    d=t.start('2018-06')
    t.resume(d,2)
    assert d['status']=='paused'
    f=t.folder/(d['id']+'.json')
    d=json.loads(f.read_text('utf8'))
    t.resume(d)
    assert d['results']['verify']['delta']==-2050327
    assert sum(e[1]=='sales' for e in d['events'])==1
    assert not f.with_suffix('.md').exists()
    d['results']['split']['volume']+=1
    try:t.decide(d,True)
    except ArithmeticError:pass
    else:raise AssertionError()
    d=json.loads(f.read_text('utf8'));t.decide(d,True)
    assert f.with_suffix('.md').read_text('utf8')==d['preview']
    try:t.decide(d,True)
    except ValueError:pass
    else:raise AssertionError()
    d=t.start('2017-11','basic');t.resume(d)
    assert len(d['results'])==2 and d['results']['sales']['delta']>0
    t.decide(d,False)
    assert not (t.folder/(d['id']+'.md')).exists()
    d=t.start('2019-05')
    try:t.resume(d)
    except ValueError:pass
    assert d['status']=='failed'
    d=t.start('2018-06','region')
    orig=t.access
    def fail():raise TimeoutError()
    t.access=fail
    try:t.resume(d)
    except TimeoutError:pass
    assert d['status']=='failed'
    t.access=orig;t.resume(d)
    assert d['status']=='pending' and len(d['results'])==4
    print('PASS: MCP, restart, reconciliation, approval, reject, range, timeout recovery, three modes')


import os
if os.environ.get('RENDER'):
    from online_test import check
    check()
