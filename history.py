from calendar import monthrange
from statistics import median
from metrics import months,db
from collections import defaultdict
import json
from pathlib import Path

def benchmark():
    data=defaultdict(dict)
    for m,s,c,v in db.execute("""SELECT m,state,category,sum(price) FROM items JOIN facts USING(id)
      WHERE status='delivered' AND m BETWEEN '2017-01' AND '2018-08' GROUP BY m,state,category"""):
        data[m][s,c]=v
    def days(m):return monthrange(*map(int,m.split('-')))[1]
    results={}
    for i in range(6,len(months)):
        m=months[i]; history=months[i-6:i];prev=history[-1]
        candidates=set().union(*(data[j] for j in history))
        rows=[]
        for s,c in sorted(candidates):
            seq=[data[j].get((s,c),0)/days(j) for j in history]
            if sum(x>0 for x in seq)<5:continue
            med=median(seq);mad=median(abs(x-med) for x in seq)
            if mad<=0:continue
            actual=data[m].get((s,c),0)
            expected=round(med*days(m))
            naive=round(seq[-1]*days(m))
            score=(actual/days(m)-med)/(1.4826*mad)
            rows.append([s,c,actual,expected,naive,round(score,3),actual-data[prev].get((s,c),0)])
        results[m]=rows
    return results
if __name__=='__main__':
    result=benchmark()
    for m,rows in result.items():
        print(m,len(rows),min(rows,key=lambda r:r[6])[:2],min(rows,key=lambda r:r[5])[:2])
    rows=sum([r for m,r in result.items() if m<'2018-08'],[])
    print(len(rows),[round(sum(abs(r[2]-r[j]) for r in rows)/sum(r[2] for r in rows),4) for j in (3,4)])
    Path('history.json').write_text(json.dumps(result),encoding='utf8')
