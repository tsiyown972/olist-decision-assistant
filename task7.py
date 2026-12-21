import json,sys,subprocess,uuid,os,datetime,hashlib
from pathlib import Path
from queue import Queue
from threading import Thread
base=Path(__file__).resolve().parent
folder=base/'runs'
def access():
    proc=subprocess.Popen([sys.executable,'-X','utf8',str(base/'server7.py')],stdin=-1,stdout=-1,text=True,encoding='utf8')
    lines=Queue()
    def reader():
        for line in proc.stdout:lines.put(line)
        lines.put('')
    Thread(target=reader,daemon=True).start()
    def ask(method,params={},notify=False):
        q=dict(jsonrpc='2.0',method=method,params=params)
        if not notify:q['id']=uuid.uuid4().hex
        proc.stdin.write(json.dumps(q)+'\n');proc.stdin.flush()
        if notify:return
        ans=json.loads(lines.get(timeout=20))
        if ans.get('id')!=q['id'] or 'error' in ans:raise RuntimeError(str(ans.get('error')))
        return ans['result']
    return proc,ask
def plan(d):
    r=d['results'];m=d['month']
    for k in ['sales','split','categories','states','verify','buyers']:
        if k in r or k not in d.get('tools',[k]):continue
        if k=='buyers' and d['mode'] not in ('full','custom'):continue
        if k in ('split','buyers') and d['mode']=='region':continue
        if k in ('categories','states','verify') and d['mode']=='basic':continue
        a=dict(month=m)
        if k in ('states','verify'):a['category']=r['categories'][0][0]
        if k=='verify':a['state']=r['states'][0][0]
        yield k,a
def draft(d):
    r=d['results'];s=r['sales']
    def cash(n):return f'{n/100:,.2f}'
    lines=['# '+d['month']+' 经营复盘','按下单月统计已送达商品，不含运费。金额单位为巴西雷亚尔。',
    f"销售额从 {cash(s['previous'][1])} 变为 {cash(s['current'][1])}，变化 {cash(s['delta'])}。"]
    if 'split' in r:
        v=r['split']
        if v['volume']+v['ticket']!=s['delta']:raise ArithmeticError('金额不符')
        lines.append(f"订单量贡献 {cash(v['volume'])}，客单价贡献 {cash(v['ticket'])}。")
    if 'categories' in r and 'verify' not in r:
        for c in r['categories'][:3]:lines.append(f"品类 {c[0]} 销售额变化 {cash(c[-1])}。")
    if 'verify' in r:
        v=r['verify'];c=r['categories'][0]
        if not v['verified'] or v['delta']!=r['states'][0][-1]:raise ArithmeticError('交叉金额不符')
        lines.append(f"品类 {c[0]} 变化 {cash(c[-1])}，其中 {v['state']} 州变化 {cash(v['delta'])}。该州已包含在品类总额内。商品明细复核通过。")
    for key,(count,a,b) in r.get('buyers',{}).items():lines.append(f'{key}的买家有 {count} 人，销售额变化 {cash(b-a)}。')
    return '\n\n'.join(lines+['建议再查库存与访问记录，订单数据无法确定投放或缺货的影响。','查询顺序：'+' → '.join(r)])
def save(d,status,event):
    d['status']=status;d['events'].append([datetime.datetime.now().isoformat(),event])
    f=folder/(d['id']+'.json');temp=f.with_suffix('.tmp')
    temp.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8');temp.replace(f)
def start(month,mode='full',**extra):
    folder.mkdir(exist_ok=True,parents=True)
    if mode not in ['full','basic','region']:raise ValueError('模式应为 full/basic/region')
    d=dict(id=uuid.uuid4().hex[:12],month=month,mode=mode,results={},events=[])
    if extra:d.update(mode='custom',**extra)
    save(d,'running','创建');return d
def resume(d,pause=0):
    if d['status'] not in ('running','failed','paused'):raise ValueError('任务已结束或正在等待确认')
    db=base/'shop.db'
    proc=None
    try:
        stamp=hashlib.sha256(db.read_bytes()).hexdigest()
        if stamp!=d.setdefault('stamp',stamp):raise ValueError('数据已更新，请新建任务')
        proc,ask=access()
        ask('initialize',dict(protocolVersion='2025-06-18',capabilities={},clientInfo=dict(name='review',version='1')))
        ask('notifications/initialized',notify=True)
        tools={x['name'] for x in ask('tools/list')['tools']}
        for k,a in plan(d):
            if k not in tools:raise ValueError(k)
            reply=ask('tools/call',dict(name=k,arguments=a))
            val=reply['content'][0]['text']
            if reply['isError']:raise ValueError(val)
            d['results'][k]=json.loads(val);save(d,'running',k)
            if len(d['results'])==pause:return save(d,'paused','暂停')
        d['preview']=draft(d);save(d,'pending','等待确认')
    except Exception as e:
        save(d,'failed',type(e).__name__+' '+str(e));raise
    finally:
        if proc:
            proc.kill();proc.wait()
def decide(d,yes):
    if d['status']!='pending':raise ValueError('当前不可审批')
    if not yes:return save(d,'rejected','拒绝')
    if draft(d)!=d['preview']:raise ValueError('草稿已变化')
    f=folder/(d['id']+'.md');tmp=f.with_suffix('.part')
    tmp.write_text(d['preview'],encoding='utf8');tmp.replace(f)
    save(d,'approved','确认导出')
if __name__=='__main__':
    args=sys.argv[1:]
    if args==['list']:
        for f in folder.glob('*.json'):
            d=json.loads(f.read_text('utf8'));print(d['id'],d['month'],d['status'])
        sys.exit()
    if args and args[0]=='resume':
        i=args[1]
        if len(i)!=12 or not i.isalnum():sys.exit('无效编号')
        d=json.loads((folder/(i+'.json')).read_text('utf8'))
    else:d=start(args[0] if args else '2018-06',args[1] if len(args)>1 else 'full')
    print('任务编号',d['id'])
    if d['status']!='pending':resume(d)
    print(d['preview'])
    choice=input('输入 YES 导出，NO 拒绝，回车稍后处理：')
    if choice in ('YES','NO'):decide(d,choice=='YES')
    print(d['status'],folder)

