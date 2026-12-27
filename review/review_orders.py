"""只读现有 shop.db，生成履约、对账及经营复盘数据。"""

import calendar
import sqlite3
from pathlib import Path


def load(path):
    src = Path(path).resolve()
    if not src.is_file():
        raise FileNotFoundError("请先在仓库根目录建好 shop.db，或指定已有数据库文件。")
    con = sqlite3.connect(src.as_uri() + "?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")

    def q(sql, *args):
        return con.execute(sql, args).fetchall()

    sizes = [
        q(f"SELECT count(*) FROM {t}")[0][0]
        for t in ["orders", "items", "payments", "facts"]
    ]
    # 先分别汇总，避免同一订单出现多件商品、多次支付时彼此相乘。
    join = """WITH i AS (
         SELECT id,sum(price) goods,sum(freight) fee,count(*) lines FROM items GROUP BY id),
         p AS (SELECT id,sum(paid) paid,count(*) pays FROM payments GROUP BY id),
         a AS (SELECT o.id,o.m,o.state,o.status,i.lines,p.pays,i.goods,i.fee,p.paid,
         p.paid-i.goods-i.fee diff FROM orders o LEFT JOIN i USING(id) LEFT JOIN p USING(id)) """
    cnt, double = q(join + "SELECT count(*),sum(lines>1 AND pays>1) FROM a")[0]
    assert (
        sizes[0] == sizes[3] == cnt == q("SELECT count(distinct id) FROM facts")[0][0]
    )
    assert (
        q(
            join
            + """SELECT count(*) FROM a LEFT JOIN facts f USING(id)
          WHERE f.id IS NULL OR a.goods IS NOT f.sales OR a.fee IS NOT f.fee OR a.paid IS NOT f.paid"""
        )[0][0]
        == 0
    )
    # 金额按分核对，只在展示时折算为雷亚尔。
    discrepancies = q(
        join
        + """SELECT id,m,state,lines,coalesce(pays,0),goods,fee,paid,diff
          FROM a WHERE status='delivered' AND (diff IS NULL OR diff<>0)
          ORDER BY abs(diff) DESC,id"""
    )
    checked = q(
        join
        + """SELECT count(*),sum(diff=0),sum(diff IS NULL),sum(abs(diff)),sum(diff)
          FROM a WHERE status='delivered'"""
    )[0]
    assert checked[0] == checked[1] + len(discrepancies)
    # 按下单月统计已送达且有时效标记的订单。每单权重相同。
    times = q("""SELECT m,state,count(*),sum(late) FROM orders WHERE status='delivered'
           AND late IS NOT NULL AND m BETWEEN '2017-01' AND '2018-08' GROUP BY m,state ORDER BY 1,2""")
    # 全部下单记录用于预估订单处理量。避免借用事后才知道的送达状态。
    volumes = {
        (m, s): n for m, s, n in q("SELECT m,state,count(*) FROM orders GROUP BY 1,2")
    }
    months = [f"{y}-{m:02}" for y in (2017, 2018) for m in range(1, 13)][:19]
    states = sorted({s for m, s in volumes if m in months[:6]})

    def days(m):
        return calendar.monthrange(*map(int, m.split("-")))[1]

    forecast = []
    for k, m in enumerate(months):
        if k < 6:
            continue
        for s in states:
            perday = [volumes.get((j, s), 0) / days(j) for j in months[k - 3 : k]]
            one = round(perday[-1] * days(m))
            three = round(
                (0.5 * perday[2] + 0.3 * perday[1] + 0.2 * perday[0]) * days(m)
            )
            n = volumes.get((m, s), 0)
            forecast.append([m, s, n, one, three, abs(one - n), abs(three - n)])
    # 按订单计客单价，品类归属按商品行，禁止将整单金额重复分配给多个品类。
    totals = q("""SELECT m,count(*),sum(sales),sum(fee),count(distinct buyer) FROM facts
          WHERE status='delivered' AND m BETWEEN '2017-01' AND '2018-08' GROUP BY 1 ORDER BY 1""")
    category = q("""SELECT category,state,sum(CASE WHEN m='2018-05' THEN price ELSE 0 END),
             sum(CASE WHEN m='2018-06' THEN price ELSE 0 END)
          FROM orders JOIN items USING(id) WHERE status='delivered' AND m IN ('2018-05','2018-06')
          GROUP BY 1,2 ORDER BY 1,2""")
    buyers = q("""WITH b AS (SELECT buyer,
              sum(CASE WHEN m='2018-05' THEN sales ELSE 0 END) x,
              sum(CASE WHEN m='2018-06' THEN sales ELSE 0 END) y,
              max(m='2018-05') had,max(m='2018-06') has
              FROM facts WHERE status='delivered' AND m IN ('2018-05','2018-06') GROUP BY buyer)
              SELECT had,has,count(*),sum(x),sum(y) FROM b GROUP BY had,has ORDER BY had DESC,has""")
    for j, m in enumerate(("2018-05", "2018-06")):
        t = next(a for a in totals if a[0] == m)
        assert t[2] == sum(a[2 + j] for a in category) == sum(a[3 + j] for a in buyers)
        assert t[4] == sum(a[2] for a in buyers if a[j])
    regional = q("""SELECT state,
            sum(CASE WHEN m='2018-05' THEN fee ELSE 0 END),
            sum(CASE WHEN m='2018-06' THEN fee ELSE 0 END),
            sum(CASE WHEN m='2018-05' THEN 1 ELSE 0 END),
            sum(CASE WHEN m='2018-06' THEN 1 ELSE 0 END)
            FROM facts WHERE status='delivered' AND m IN ('2018-05','2018-06') GROUP BY state""")
    details = q("""SELECT category,state,m,count(distinct buyer),count(*),sum(price)
            FROM orders JOIN items USING(id) WHERE status='delivered' AND m IN ('2018-05','2018-06')
            GROUP BY category,state,m""")
    for j, m in enumerate(("2018-05", "2018-06")):
        t = next(a for a in totals if a[0] == m)
        assert t[3] == sum(x[1 + j] for x in regional)
        assert t[2] == sum(x[5] for x in details if x[2] == m)
    con.close()
    return {
        "sizes": sizes,
        "double": double,
        "check": list(checked),
        "diff": discrepancies,
        "times": times,
        "forecast": forecast,
        "totals": totals,
        "category": category,
        "buyers": buyers,
        "regional": regional,
        "details": details,
    }
