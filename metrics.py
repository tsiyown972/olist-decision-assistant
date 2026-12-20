import sqlite3, os, re, math
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)
db = sqlite3.connect("file:shop.db?mode=ro", uri=True)
months = [
    r[0]
    for r in db.execute(
        "select distinct m from facts where m between '2017-01' and '2018-08' order by m"
    )
]
metrics = dict(
    销售额="sum(sales)/100.0",
    订单量="count(*)",
    客单价="avg(sales)/100.0",
    买家数="count(distinct buyer)",
    运费="sum(fee)/100.0",
    支付额="sum(paid)/100.0",
    延迟率="avg(late)*100",
    件数="sum(units)",
    复购买家数="sum(rep)",
    复购率="avg(rep)*100",
)
alias = {
    "成交额": "销售额",
    "卖了多少钱": "销售额",
    "订单数": "订单量",
    "下单量": "订单量",
    "客单金额": "客单价",
    "用户数": "买家数",
    "买家人数": "买家数",
    "邮费": "运费",
    "支付金额": "支付额",
    "晚到比例": "延迟率",
    "销量": "件数",
    "复购人数": "复购买家数",
    "回购率": "复购率",
}


def plan(q, v=2):
    if re.search(
        "利润|转化|流量|广告|成本|退款|同比|季度|取消|预测|毛利|周|按天|排除|仅看|只看|城市|店铺|卖家",
        q,
    ):
        raise ValueError("超出可查范围，请选择单月指标。")
    dates = re.findall(r"(20\d\d)[年/-](\d{1,2})", q)
    if len(dates) != 1:
        raise ValueError("请指定一个月份，如 2018年6月。")
    y, m = dates[0]
    terms = {k: k for k in metrics}
    if v == 2:
        terms.update(alias)
    hits = [k for k in sorted(terms, key=len, reverse=True) if k in q]
    if not hits:
        raise ValueError("请指定一个指标，例如销售额。")
    if any(k not in hits[0] for k in hits):
        raise ValueError("一次请查询一个指标。")
    return [
        y + "-" + m.zfill(2),
        terms[hits[0]],
        "品类" if "品类" in q or "类目" in q else "州",
    ]


def query(m, k, d):
    if m not in months[1:] or k not in metrics or d not in ["州", "品类"]:
        raise ValueError("月份限 2017-02 至 2018-08，请核对指标与维度。")
    if d == "品类" and k not in ["销售额", "件数", "运费"]:
        raise ValueError("按品类仅支持销售额、件数和运费，避免跨品类订单重复统计。")
    old = months[months.index(m) - 1]
    sqls = []

    def take(s, p):
        sqls.append(s + "  " + str(p))
        return db.execute(s, p).fetchall()

    def calc(t):
        base = "from facts where status='delivered' and m=?"
        if "复购" in k:
            base = (
                "from (select buyer,state,count(*)>1 rep "
                + base
                + " group by buyer,state)"
            )

        def val(group):
            if "复购" in k and not group:
                return take(
                    "select " + metrics[k] + " " + base.replace("buyer,state", "buyer"),
                    (t,),
                )[0][0]
            return take(
                "select "
                + ("state," if group else "")
                + metrics[k]
                + " "
                + base
                + (" group by state" if group else ""),
                (t,),
            )

        a = val(False)
        total = a if "复购" in k else a[0][0]
        if d == "州":
            sub = dict(val(True))
        else:
            sub = dict(
                take(
                    "select category,"
                    + {
                        "销售额": "sum(price)/100.0",
                        "件数": "count(*)",
                        "运费": "sum(freight)/100.0",
                    }[k]
                    + " from items join facts using(id) where m=? and status='delivered' group by category",
                    (t,),
                )
            )
        if k in ["销售额", "件数", "运费", "订单量", "支付额"] and not math.isclose(
            sum(sub.values()), total
        ):
            raise ArithmeticError("分组不平")
        return total, sub

    a, l = calc(old)
    b, r = calc(m)
    add = k in ["销售额", "件数", "运费", "订单量", "支付额"]
    changes = sorted(
        [
            [i, l.get(i, 0), r.get(i, 0), r.get(i, 0) - l.get(i, 0)]
            for i in sorted(set(l) | set(r) if add else set(l) & set(r))
        ],
        key=lambda x: -abs(x[3]),
    )
    return dict(month=m, old=old, k=k, d=d, a=a, b=b, rows=changes, sql=sqls, add=add)
