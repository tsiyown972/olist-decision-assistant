"""Reconcile order, item and buyer views. Monetary amounts in integer cents."""
from collections import defaultdict
import re
from metrics import db, months

def check(ok):
    if not ok:
        raise ArithmeticError('对账失败，已停止输出。')

def report(m, category=None, region=None):
    if m not in months[1:]:
        raise ValueError('请选择有效月份')
    prev=months[months.index(m)-1]
    sql=[]
    def read(stmt):
        sql.append(stmt+' '+repr((prev,m)))
        return db.execute(stmt,(prev,m))
    total=list(read("""SELECT m,sum(sales),count(*),count(distinct buyer)
    FROM facts WHERE status='delivered' AND m IN (?,?) GROUP BY m ORDER BY m"""))
    def pairs():
        return defaultdict(lambda:[0,0])
    cats,states,cells,users,sku,orders=[pairs() for _ in range(6)]
    for month,c,s,b,i,p in read("""SELECT m,category,state,buyer,id,price FROM facts
    JOIN items USING(id) WHERE status='delivered' AND m IN (?,?)"""):
        j=int(month==m)
        for d,k in [(cats,c),(states,s),(cells,(c,s)),(users,b)]:
            d[k][j]+=p
        if category is None or c==category:
            sku[s][j]+=p
    for month,b,sales in read("""SELECT m,buyer,sum(sales) FROM facts
    WHERE status='delivered' AND m IN (?,?) GROUP BY m,buyer"""):
        orders[b][int(month==m)]=sales
    check(users==orders)
    def sums(d):
        return [sum(v[j] for v in d.values()) for j in range(2)]
    for d in (cats,states,cells,users):
        check(sums(d)==[t[1] for t in total])
    if category and category not in cats or region and region not in states:
        raise ValueError('该细分在两个月均无记录')
    check(sums(sku)==(cats[category] if category else sums(states)))
    scope=cats[category] if category else sums(states)
    delta=scope[1]-scope[0]
    def ranks(d):
        return sorted([[k,a,b,b-a] for k,(a,b) in d.items()],key=lambda r:(r[3],r[0]))
    grouped=pairs()
    for (c,s),v in cells.items():
        if not region or s==region:
            for j in range(2):grouped[c][j]+=v[j]
    check(sums(grouped)==(states[region] if region else sums(cats)))
    cohorts=defaultdict(lambda:[0,0,0])
    seen=[set(row[0] for row in db.execute("SELECT DISTINCT buyer FROM facts WHERE status='delivered' AND m=?",(t,))) for t in (prev,m)]
    for b,(x,y) in users.items():
        key='两月均购买' if b in seen[0] and b in seen[1] else ('仅上月购买' if b in seen[0] else '仅本月购买')
        r=cohorts[key];r[0]+=1;r[1]+=x;r[2]+=y
    check([sum(r[j] for r in cohorts.values()) for j in (1,2)]==sums(users))
    # Daily sales sensitivity: symmetric split between calendar length and daily rate
    from calendar import monthrange
    days=[monthrange(*map(int,t.split('-')))[1] for t in (prev,m)]
    x,y=scope
    effect=round((days[1]-days[0])*(x/days[0]+y/days[1])/2)
    chosen=cells.get((category,region),[0,0]) if category and region else None
    return dict(cells=[[c,s,*v] for (c,s),v in cells.items()],m=m,prev=prev,total=total,categories=ranks(cats),states=ranks(sku),
        regionCategories=ranks(grouped),buyers=dict(cohorts),scope=scope,delta=delta,
        category=category,region=region,chosen=chosen,days=days,calendar=effect,
        daily=delta-effect,sql=sql,positive=sum(max(0,r[3]) for r in ranks(sku)),
        negative=sum(min(0,r[3]) for r in ranks(sku)))

def respond(q,state,original,planner):
    state=state or {}
    if not re.fullmatch(r'(?:(?:20\d\d[-年/]\d{1,2}月?)\s*)?(?:哪个品类跌得最多|哪类商品跌得最多|主要跌在哪个州|哪个州跌得最多|两者重叠多少|哪些州抵消了跌幅|买家变化|按天数拆解)',q.strip()):
        return original(q,{k:v for k,v in state.items() if k not in ('cat','region')},planner)
    date=re.match(r'(20\d\d)[年/-](\d+)',q.strip())
    m=date[1]+'-'+date[2].zfill(2) if date else state.get('m')
    cat=None if date else state.get('cat')
    reg=None if date else state.get('region')
    def msg(t,status='clarify',data=None):
        return dict(text=t,status=status,state=dict(m=m,k='销售额',cat=cat,region=reg),
            steps=['订单与明细逐买家核对','州与品类交叉核算'] if data else [],sql=data['sql'] if data else [])
    if m not in months[1:]:return msg('请先指定月份，例如 2018年6月哪个品类跌得最多')
    if '重叠' in q and not (cat and reg):return msg('先选择品类，再问主要跌在哪个州。')
    def money(n):return f'{n/100:+,.2f}'
    if '品类' in q or '哪类' in q:cat=reg=None
    try:d=report(m,cat,reg)
    except ValueError:
        cat=reg=None
        return msg('该条件没有记录，请重新指定品类。')
    except ArithmeticError:return msg('订单与明细没有对上，暂不展示金额。','error')
    if '品类' in q or '哪类' in q:
        row=d['categories'][0]
        if row[3]>=0:return msg('当月没有下跌品类。','ok',d)
        cat=row[0];t=f'{cat} 变化 {money(row[3])}。可追问“主要跌在哪个州”。'
    elif '抵消' in q:
        t='增长州合计 '+money(d['positive'])+'，增长前三：'+('、'.join(r[0]+money(r[3]) for r in d['states'][::-1][:3] if r[3]>0) or '无')
    elif '州' in q:
        row=d['states'][0]
        if row[3]>=0:return msg('没有下跌州。','ok',d)
        reg=row[0];t=f'{reg} 变化 {money(row[3])}。'
    elif '重叠' in q:
        a,b=d['chosen'];t=f'{reg} 与该品类交叉金额变化 {money(b-a)}，包含在两种汇总内，不能重复相加。'
    elif '买家' in q:
        cat=reg=None;t='；'.join(f'{k} {n}人，变化 {money(b-a)}' for k,(n,a,b) in d['buyers'].items())
    else:t=f"自然日数量贡献 {money(d['calendar'])}，日均金额贡献 {money(d['daily'])}。"
    return msg(f"{m} · {cat or '全平台'} · R$（按下单月统计已送达商品，不含运费）\n"+t,'ok',d)

