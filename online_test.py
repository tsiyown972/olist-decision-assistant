"""Run against a fresh Olist build. No external model requests."""
import re
import time
import online

def check():
    online.model=None
    def client():
        c=online.app.test_client()
        base='https://localhost'
        def read(path):
            res=c.get(path,base_url=base)
            assert res.status_code==200,path
            return res.get_data(as_text=True)
        html=read('/')
        token=re.search(r"'X-Session':'([0-9a-f]+)'",html)[1]
        for path in ['/tasks','/explore','/monthly','/research','/dashboard.html','/review/index.html']:
            assert 'SESSION_TOKEN' not in read(path)
        def post(path,**data):
            res=c.post(path,base_url=base,json=data,headers={'X-Session':token})
            assert res.status_code==200
            return res.get_json()
        return post
    a,b=client(),client()
    ctx=''
    for q,value in [('2018年6月销售额为什么下降','856,077.86'),('2018年6月哪个品类跌得最多','watches_gifts'),('主要跌在哪个州','SP'),('两者重叠多少','20,503.27'),('2018年6月订单量','6,099'),('2018年6月延迟率','1.16'),('2018年3月首单签收后30天复购率','30')]:
        r=a('/ask',q=q,context=ctx)
        assert value in r['text'],(q,r['text'])
        ctx=r['context']
    assert a('/diagnose',m='2018-06',c='watches_gifts',s='SP')['chosen']==[4748002,2697675]
    q='2018年6月销售额为什么下降'
    plan=a('/jobs',op='plan',question=q)
    assert len(plan['tools'])==6
    job=a('/jobs',op='create',mode='custom',question=q,**plan)
    for i in range(200):
        d=a('/jobs',op='read')['rows'][0]
        if d['status']!='running':break
        time.sleep(.1)
    assert d['status']=='pending',d['status']
    assert not b('/jobs',op='read')['rows']
    a('/jobs',op='approve',id=job['id'],preview=d['preview'])
    assert a('/jobs',op='download',id=job['id'])['md']
    assert 'md' not in b('/jobs',op='download',id=job['id'])
    online.model=lambda ctx:({'tool':'结束'},1)
    assert 'DeepSeek' in a('/ask',q=q)['source']
    online.model=lambda ctx:({'tool':'不支持'},1)
    assert '重算' in a('/ask',q=q)['source']
    print('PASS: web pages, follow-ups, metrics, category-state check, tasks, approval, isolation, stub planner and fallback')
