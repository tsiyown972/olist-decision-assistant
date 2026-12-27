"""Olist 订单履约与销售分析。复核原始记录，导出 CSV 和离线页面。"""

import csv
import json
import sys
from collections import Counter
from pathlib import Path

from review_orders import load

root = Path(__file__).resolve().parent


def fmt(n):
    return f"{n / 100:,.2f}" if n is not None else "无记录"


def pct(n, d):
    return f"{n / d:.2%}" if d else "—"


def agg(rows, i):
    return sum(x[i] for x in rows)


def generate():
    d = load(sys.argv[1] if len(sys.argv) > 1 else root.parent / "shop.db")
    assert d["check"] == [96478, 95908, 1, 323300, 283148] and d["double"] == 275
    marked = [x for x in d["diff"] if abs(x[8] or 0) >= 1000]
    assert (len(marked), sum(abs(x[8]) for x in marked)) == (98, 249204)
    assert [
        [agg([x for x in d["forecast"] if x[0].startswith(y)], i) for i in (2, 5, 6)]
        for y in ["2017", "2018"]
    ] == [[30490, 6949, 5900], [47479, 4442, 4626]]
    assert [
        list(x[3:]) for x in d["details"] if x[0] == "watches_gifts" and x[1] == "SP"
    ] == [[230, 248, 4748002], [166, 182, 2697675]]

    assert d["sizes"] == [99441, 112650, 103886, 99441]
    assert len(d["diff"]) == 570
    months = {r[0]: list(r[1:4]) for r in d["totals"]}
    assert months["2018-05"] == [6749, 97754469, 15122983]
    assert months["2018-06"] == [6099, 85607786, 15590043]
    assert sum(x[2] for x in d["regional"]) - sum(x[1] for x in d["regional"]) == 467060
    a, b = months["2018-05"], months["2018-06"]
    count_effect = (b[0] - a[0]) * (b[1] / b[0] + a[1] / a[0]) / 2
    assert (
        round(count_effect) == -9269212
        and round(b[1] - a[1] - count_effect) == -2877471
    )

    panels = []

    def panel(
        tab,
        title,
        copy,
        stats,
        headers,
        rows,
        method,
        note,
        filter_name="筛选",
        default="全部",
    ):
        panels.append(
            {
                "tab": tab,
                "title": title,
                "copy": copy,
                "stats": stats,
                "heads": headers.split("|"),
                "rows": rows,
                "method": method,
                "note": note,
                "label": filter_name,
                "default": default,
            }
        )

    regions = {
        "SP": "圣保罗",
        "RJ": "里约热内卢",
        "MG": "米纳斯吉拉斯",
        "ES": "圣埃斯皮里图",
        "BA": "巴伊亚",
        "RS": "南里奥格兰德",
    }

    def state(s):
        return s + " " + regions.get(s, "") if s in regions else s

    tim = {
        (m[-2:], s): (n, j)
        for m, s, n, j in d["times"]
        if m in ("2018-02", "2018-03", "2018-04")
    }
    rows = []
    for s in sorted({k for m, k in tim}):
        n, late_feb = tim["02", s]
        N, late_mar = tim["03", s]
        p, z = tim["04", s]
        rows.append(
            [
                "净增加" if late_mar > late_feb else "持平或减少",
                state(s),
                n,
                late_feb,
                pct(late_feb, n),
                N,
                late_mar,
                pct(late_mar, N),
                late_mar - late_feb,
                pct(z, p),
            ]
        )
    rows.sort(key=lambda t: -t[8])
    assert agg(rows, 8) == 402 and rows[0][8] == 109 and rows[0][1].startswith("MG")
    assert round(sum(x[5] * x[3] / x[2] for x in rows) / agg(rows, 5) * 100, 2) == 13.70
    panel(
        "配送延迟",
        "3 月延迟订单的增量集中在哪些地区？",
        "里约热内卢州延迟总量最高，3 月比 2 月少 1 单。要查新增的 402 单，米纳斯吉拉斯州从 66 单增至 175 单，贡献了约 27% 的净增量。",
        [
            ("2 月延迟", "926 / 6,555"),
            ("3 月延迟", "1,328 / 7,003"),
            ("延迟率变化", "14.13% → 18.96%"),
        ],
        "地区|2 月订单|2 月延迟|2 月延迟率|3 月订单|3 月延迟|3 月延迟率|净增单量|4 月延迟率",
        rows,
        "按下单月比较已送达且签收日期可用的订单。签收日期晚于预计送达日计延迟。以 3 月各地订单量乘 2 月当地延迟率，合计约 959 单，只占 13.70%。地区占比变化解释不了实际升幅。",
        "先按新增单量查波动，再按延迟总量安排日常跟进。下一步要补发货和揽收时间，才能区分商家备货与运输环节。4 月延迟率回落不代表采取过措施。",
        "净增方向",
    )
    rows = []
    for oid, m, s, lines, pays, g, f, p, dif in d["diff"]:
        bucket = (
            "缺少支付记录"
            if dif is None
            else ("差额至少 10" if abs(dif) >= 1000 else "差额不足 10")
        )
        rows.append(
            [bucket, str(oid), m, s, lines, pays, fmt(g), fmt(f), fmt(p), fmt(dif)]
        )
    panel(
        "订单对账",
        "先查哪一批订单，能覆盖大部分差额？",
        "在 569 笔金额不一致的订单中，98 笔差额至少为 10 雷亚尔，合计 2,492.04 雷亚尔，占绝对差额的 77.1%。另有 1 笔缺少支付记录，先查记录是否完整。",
        [
            ("核对范围", "96,478 单"),
            ("金额相符", "95,908 单"),
            ("绝对差额合计", "3,233.00"),
        ],
        "订单序号|月份|地区|件数|支付笔数|商品金额|运费|支付金额|差额",
        rows,
        "99,441 笔订单中，275 笔同时有多行商品和多次支付。分别把 112,650 条商品和 103,886 条支付按订单加总后再关联。差额等于支付金额减去商品金额及运费，按分核对，按绝对值排序。序号为本地数据库编号。",
        "例如第 11791 号订单，1,586.47 − 1,299.00 − 104.66 ＝ 182.81。记录仅提示需要核查，缺少结算、优惠与退款凭证时不能判为损失。10 雷亚尔仅用于安排核对顺序。",
        "差额范围",
        "差额至少 10",
    )
    rows = []
    for s, f0, f1, n0, n1 in sorted(d["regional"], key=lambda t: t[1] - t[2]):
        rows.append(
            [
                "增加" if f1 > f0 else "减少或持平",
                state(s),
                n0,
                n1,
                fmt(f0),
                fmt(f1),
                fmt(f1 - f0),
                fmt(f0 / n0),
                fmt(f1 / n1),
            ]
        )
    assert rows[0][1].startswith("MG") and rows[0][6] == "1,871.02"
    panel(
        "运费变化",
        "订单少了 650 笔，运费为何仍有增长？",
        "按下单月统计最终送达的订单，5 月到 6 月的单均运费由 22.41 增至 25.56 雷亚尔。米纳斯吉拉斯州运费增加 1,871.02 雷亚尔，占全站净增额约 40%。",
        [
            ("5 月订单运费", "151,229.83"),
            ("6 月订单运费", "155,900.43"),
            ("净增加", "4,670.60"),
        ],
        "地区|5 月订单|6 月订单|5 月运费|6 月运费|运费变化|5 月单均|6 月单均",
        rows,
        "每单先加总全部商品行的运费，再按州与月份汇总。单均运费等于订单运费总和除以订单量。分地区净变动相加等于全站变动。",
        "订单记录的运费与承运商向平台结算的成本口径不同。复核时应补发货地、计费重量和合同价格，才能判断运费上涨的具体原因。",
        "变化方向",
    )
    rows = [
        [m[:4] + " 年", m, s, n, u, v, f, g] for m, s, n, u, v, f, g in d["forecast"]
    ]
    panel(
        "订单量预测",
        "用上月日均量还是近三个月加权？",
        "2017 年下半年，三个月加权的误差率为 19.35%，低于上月日均法的 22.79%。2018 年前 7 个月，结果反转。两种方法都保留，月末按地区比较偏差。",
        [
            ("逐月检验", "27 地区 × 13 月"),
            ("2018 上月日均法", "9.36%"),
            ("2018 三个月加权法", "9.74%"),
        ],
        "月份|地区|下单量|上月法预测|加权法预测|上月法绝对误差|加权法绝对误差",
        rows,
        "按所有下单记录预测订单处理量，不用事后才知道的签收状态。将上月日均量，或最近 3 个月日均量按从近到远 50%、30%、20% 加权，再乘目标月天数，取整。误差率为各地区各月绝对误差之和除以同期实际总量。",
        "2018 年 7 月圣保罗州实际下单 2,777 笔，上月法预计 2,865 笔，加权法 3,027 笔。单月案例用于核对算法，不能代替全期比较。这里估计订单处理量，不等同于单品补货量。",
        "期间",
        "2018 年",
    )
    cc = Counter()
    for cat, s, x, y in d["category"]:
        cc[cat] += y - x
    names = {
        "watches_gifts": "手表与礼品",
        "garden_tools": "园艺工具",
        "sports_leisure": "运动休闲",
        "health_beauty": "健康与美容",
        "bed_bath_table": "家纺与餐厨",
        "housewares": "家居用品",
        "computers_accessories": "电脑配件",
        "furniture_decor": "家具与装饰",
        "auto": "汽车用品",
        "cool_stuff": "创意商品",
        "telephony": "电话设备",
        "perfumery": "香水",
        "toys": "玩具",
        "baby": "母婴",
        "stationery": "文具",
    }
    ds = {(cat, s, m): [n, u] for cat, s, m, n, u, _ in d["details"]}
    rows = []
    for c, s, x, y in sorted(d["category"], key=lambda t: (cc[t[0]], t[3] - t[2])):
        n, u = ds.get((c, s, "2018-05"), [0, 0])
        N, U = ds.get((c, s, "2018-06"), [0, 0])
        name = names.get(c, c)
        rows.append(
            [
                name,
                name,
                state(s),
                fmt(x),
                fmt(y),
                fmt(y - x),
                n,
                N,
                fmt(x / u) if u else "—",
                fmt(y / U) if U else "—",
            ]
        )
    assert cc["watches_gifts"] == -3433741
    panel(
        "销售复盘",
        "销售额下滑，先看订单量，再查品类和地区",
        "2018 年 6 月商品销售额环比下降 12.43%。约 76.3% 的降幅来自订单减少。按金额看，手表与礼品类下降最多，销售额少了 34,337.41 雷亚尔，其中圣保罗州减少 20,503.27 雷亚尔。",
        [
            ("订单量", "6,749 → 6,099"),
            ("订单量影响", "−92,692.12"),
            ("客单价影响", "−28,774.71"),
        ],
        "品类|地区|5 月销售额|6 月销售额|变动|5 月买家|6 月买家|5 月件均价|6 月件均价",
        rows,
        "按下单月统计已送达商品金额，不含运费，5 月 977,544.69，6 月 856,077.86。用订单量变化乘两月客单价的平均值，剩余为客单价影响。同一品类同一州按买家去重。一个买家可跨品类，各行人数不可相加。",
        "圣保罗州该品类的买家从 230 人降至 166 人，销售件数从 248 件降至 182 件。件均价下降也可能是低价商品占比提高。要判断流量、转化还是价格变化，还需访问和同款商品数据。",
        "品类",
        "手表与礼品",
    )

    files = ["delivery", "reconciliation", "freight", "forecast", "sales"]
    assert [len(p["rows"]) for p in panels] == [27, 570, 27, 351, 814]
    for name, p in zip(files, panels, strict=True):
        with (root / (name + ".csv")).open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(p["heads"])
            for row in p["rows"]:
                assert len(row) == len(p["heads"]) + 1
                writer.writerow(
                    [
                        v.replace(",", "")
                        if isinstance(v, str)
                        and v.replace(",", "").replace(".", "").lstrip("-").isdigit()
                        else v
                        for v in row[1:]
                    ]
                )
        print(p["tab"], len(p["rows"]))
    template = (root / "layout.html").read_text(encoding="utf-8")
    data = json.dumps(panels, ensure_ascii=False, separators=(",", ":")).replace(
        "<", r"\u003c"
    )
    (root / "index.html").write_text(
        template.replace("@@DATA@@", data), encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    generate()
