import json,re,threading,traceback
import task7 as task
from metrics import months
active=set()
def load(i):
    if not re.fullmatch('[a-f0-9]{12}',i):raise ValueError('编号无效')
    d=json.loads((task.folder/(i+'.json')).read_text('utf8'))
    if d['id']!=i:raise ValueError('任务记录异常')
    return d

def work(d):
    try:task.resume(d)
    except Exception:traceback.print_exc()
    finally:active.discard(d['id'])

order=['sales','split','categories','states','verify','buyers']
def propose(q):
    if not isinstance(q,str) or len(q)>180:raise ValueError('请用一句话描述问题')
    dates=re.findall(r'(\d{4})[-年/](\d{1,2})(?!\d)',q)
    if len(dates)!=1:raise ValueError('请指定一个月份，例如 2018年6月，默认与上月比较')
    y,m=dates[0];month=f'{y}-{int(m):02}'
    if month not in months[1:]:raise ValueError('该月份缺少对比数据，请参考下方月份列表')
    if re.search('利润|投放|库存|流量|广告|成本|同比|预测|复购率|延迟|运费|转化|[a-zA-Z]{2,}',q):
        raise ValueError('这里支持全平台销售额环比，暂不支持指定品类、州或其他指标')
    if not re.search('销售|成交|订单|客单|买家|品类|地区|州|复盘|营收',q):raise ValueError('请说明要分析的内容，例如 2018年6月销售额为什么下降')
    full=bool(re.search('复盘|为什么|原因|全面|怎么回事',q))
    keys=['sales']
    for k,pat in [('split','订单|客单|拆解'),('categories','品类|类目'),('states','地区|区域|州'),('buyers','买家|用户|人数')]:
        if full or re.search(pat,q):keys.append(k)
    if 'states' in keys:keys+=['categories','verify']
    return dict(month=month,tools=[k for k in order if k in keys])

def handle(p):
    op=p['op']
    if op=='plan':return propose(p['question'])
    if op=='read':
        rows=[]
        for f in task.folder.glob('*.json'):
            try:
                d=load(f.stem)
                if d['id'] in active:d['status']='running'
                elif d['status']=='running':d['status']='paused'
                rows.append(d)
            except Exception:continue
        return dict(rows=sorted(rows,key=lambda d:d['events'][0][0],reverse=True),months=months[1:])
    if op=='create':
        if p['month'] not in months[1:]:raise ValueError('请选择可分析月份')
        if active:raise ValueError('请等待当前分析结束')
        if p['mode']=='custom':
            plan=propose(p['question']);keys=p['tools']
            if plan['month']!=p['month'] or keys!=[k for k in order if k in keys] or 'sales' not in keys or ('states' in keys)!=('verify' in keys) or ('states' in keys and 'categories' not in keys):raise ValueError('步骤有误，请重新生成计划')
            d=task.start(p['month'],question=p['question'],tools=keys,suggested=plan['tools'])
        else:d=task.start(p['month'],p['mode'])
    else:
        d=load(p['id'])
        if d['id'] in active:raise ValueError('任务执行中')
        if op=='download' and d['status']=='approved':
            return dict(md=(task.folder/(d['id']+'.md')).read_text('utf8'))
        if op in ('approve','reject'):
            if d['status']!='pending' or p.get('preview')!=d['preview']:raise ValueError('草稿或状态已变，请刷新')
            d['reason']=str(p.get('reason',''))[:200]
            task.decide(d,op=='approve')
            return dict(id=d['id'])
        if op!='resume' or active or d['status'] not in ['paused','failed','running']:raise ValueError('无法继续，请检查状态')
    active.add(d['id'])
    threading.Thread(target=work,args=(d,),daemon=True).start()
    return dict(id=d['id'])
