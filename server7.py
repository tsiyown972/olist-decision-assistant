"""Local MCP tools over stdio. Monetary amounts in BRL cents."""
import sys,json
from diagnosis import report
from metrics import db,months
from functools import lru_cache
@lru_cache(maxsize=2)
def data(month):
    return report(month)
def run(name,month,category=None,state=None):
    d=data(month)
    if name=='sales':
        a,b=d['total']
        return dict(previous=a,current=b,delta=b[1]-a[1])
    if name=='split':
        a,b=d['total']
        change=round((b[2]-a[2])*(a[1]/a[2]+b[1]/b[2])/2)
        return dict(volume=change,ticket=d['delta']-change)
    if name=='buyers':return d['buyers']
    def focus(rows,delta):
        return sorted(rows,key=lambda r:(r[-1] if delta<0 else -r[-1],r[0]))[:3]
    if name=='categories':return focus(d['categories'],d['delta'])
    rows=[r for r in d['categories'] if r[0]==category]
    if not rows:raise ValueError('品类无记录')
    cells=[[s,a,b,b-a] for c,s,a,b in d['cells'] if c==category]
    if name=='states':return focus(cells,rows[0][-1])
    cell=next((r for r in cells if r[0]==state),None)
    if not cell:raise ValueError('组合无记录')
    sums=dict(db.execute("""select m,sum(price) from facts join items using(id)
       where status='delivered' and m in (?,?) and category=? and state=? group by m""",
       (d['prev'],month,category,state)))
    if [sums.get(k,0) for k in (d['prev'],month)]!=cell[1:3]:
        raise ArithmeticError('交叉金额不一致')
    return dict(category=category,state=state,delta=cell[-1],verified=True)
specs={'sales':'两月总额。每行依次为月份、商品金额分、订单数、买家数','split':'订单量与客单价贡献，单位分','buyers':'按购买月份分组，返回人数与前后月金额分','categories':'与全站变化方向排序的前三品类，名称、上月分、本月分、差额分','states':'指定品类变化前三州，州、上月分、本月分、差额分','verify':'独立 SQL 核对品类和州的交叉金额，单位分'}
def schema(k):
    props={'month':{'type':'string','enum':months[1:]}}
    if k in ('states','verify'):props['category']={'type':'string','minLength':1}
    if k=='verify':props['state']={'type':'string','minLength':1}
    return dict(name=k,description=specs[k],inputSchema=dict(type='object',properties=props,required=list(props),additionalProperties=False))
def serve():
    ready=False
    for line in sys.stdin:
        q={}
        try:
            q=json.loads(line)
            method=q['method']
            if method=='notifications/initialized':ready=True
            if 'id' not in q:continue
            p=q.get('params',{})
            if method=='initialize':
                ver=p.get('protocolVersion')
                result=dict(protocolVersion=ver if ver in ['2024-11-05','2025-03-26','2025-06-18','2025-11-25'] else '2025-06-18',capabilities={'tools':{}},serverInfo=dict(name='olist',version='7.0'))
            elif method=='ping':result={}
            elif not ready:raise ValueError()
            elif method=='tools/list':result={'tools':[schema(k) for k in specs]}
            elif method=='tools/call':
                k=p['name'];a=p['arguments']
                if set(a)!=set(schema(k)['inputSchema']['required']) or not all(isinstance(v,str) and v.strip() for v in a.values()):raise ValueError()
                try:
                    value=json.dumps(run(k,**a),ensure_ascii=False);bad=False
                except (ValueError,ArithmeticError) as e:value=str(e);bad=True
                result=dict(content=[dict(type='text',text=value)],isError=bad)
            else:raise NotImplementedError()
            out={'result':result}
        except Exception as e:
            out={'error':dict(code=-32601 if isinstance(e,NotImplementedError) else -32602,message='Unknown method or invalid parameters')}
        print(json.dumps(dict(jsonrpc='2.0',id=q.get('id') if isinstance(q,dict) else None,**out)),flush=True)
if __name__=='__main__':serve()
