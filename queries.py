"""Offline planner. Queries are compiled from an allowlist, never from model SQL."""

import re, math
import metrics as core
from decomposition import decomp

core.db.execute("pragma query_only=on")
terms = {
    **{x: x for x in core.metrics},
    **core.alias,
    "销售金额": "销售额",
    "gmv": "销售额",
    "销售收入": "销售额",
    "成交单数": "订单量",
    "购买人数": "买家数",
    "延期率": "延迟率",
    "回购": "复购率",
    "复购": "复购率",
}
defs = dict(
    销售额="按下单月汇总已送达商品金额，不含运费。品类按商品行分摊，研究报告的 mixed 则按整单归类。",
    订单量="按下单月统计最终送达的订单数。",
    客单价="销售额除以已送达订单量，单位为巴西雷亚尔。",
    买家数="按 customer_unique_id 去重，跨州人数不可直接相加。",
    运费="已送达订单商品明细中的运费之和。",
    支付额="按单汇总支付记录，含运费。与商品销售额口径不同。",
    延迟率="实际签收日期晚于承诺日的订单数，除以有签收日期的已送达订单数。",
    件数="已送达订单的商品行数。",
    复购买家数="同月有至少两笔已送达订单的买家数。州内只计算同一州的购买。",
    复购率="当月复购率指同月有至少两笔已送达订单的买家占比。首单复购率按首单购买月分组，观察签收后 30、60 或 90 天内有无再次下单并最终送达。",
)


def metrics_in(q):
    return list(
        dict.fromkeys(
            terms[u]
            for u in re.findall(
                "|".join(map(re.escape, sorted(terms, key=len, reverse=True))),
                q.lower(),
            )
        )
    )


def fmt(k, v):
    return (
        f"{v:,.2f}%"
        if k.endswith("率")
        else (
            f"{v:,.0f}"
            if k in ("买家数", "复购买家数", "订单量", "件数")
            else f"R$ {v:,.2f}"
        )
    )


def ask(q, state=None):
    q = q.strip()
    st = dict(state or {})
    z = dict(status="ok", text="", sql=[], state=st, steps=[], value=None)

    def done(msg, kind="ok"):
        z.update(status=kind, text=msg)
        return z

    def clarify(msg):
        return done(msg, "clarify")

    if not q:
        return clarify("请给出问题。")
    if re.search(
        r"利润|成本|毛利|转化|退款|流量|广告|预测|明年|同比|季度|周度|曝光|取消|按天|个月前|排除|仅看|只看|城市|卖家|店铺|渠道|折扣|[a-zA-Z]{2}州|;|--|删除|改库|\b(drop|insert|update|select|delete)\b",
        q,
        re.I,
    ):
        return done(
            "数据或查询范围不支持该请求。没有执行 SQL。可查月度商品销售额、订单、买家及首单体验。",
            "blocked",
        )
    dates = re.findall(r"(20\d\d)[年/-](\d{1,2})", q)
    if len(dates) > 1 or re.search(r"\d月.{0,4}\d+月|\d月\d+日", q):
        return clarify("请一次指定一个月份，默认与上月比较。")
    m = st.get("m")
    if dates:
        y, t = dates[0]
        m = y + "-" + t.zfill(2)
    elif re.search("上个月|上月呢|下个月|下月呢", q):
        if not m:
            return clarify("先给出基准月份。")
        i = core.months.index(m) + (1 if "下" in q else -1)
        if not 0 <= i < len(core.months):
            return clarify("已超出样本时间。")
        m = core.months[i]
    elif match := re.search(r"(\d+)月", q):
        if not m:
            return clarify("请补充年份。")
        m = m[:5] + match[1].zfill(2)
    if m and m not in core.months:
        return clarify("数据范围为 2017年1月至2018年8月。")
    if "全期" in q or "全部月份" in q:
        m = None
    st["m"] = m
    keys = metrics_in(q)
    if re.search("定义|是啥|什么意思|怎么算|口径|是什么", q) and keys:
        return done("\n".join(k + "　" + defs[k] for k in keys))
    if "差评" in q or "评价" in q:
        sql = (
            "select late,before,sum(bad_sum),sum(bad_count) from cohort"
            + (" where month=?" if m else "")
            + " group by late,before"
        )
        p = (m,) if m else ()
        a = {(l, b): (n, t) for l, b, n, t in core.db.execute(sql, p)}
        z["sql"] = [sql + str(p)]
        z["steps"] = ["读取最新评分", "比较回答和签收时间"]

        def rate(n, t):
            return f"{n}/{t}（{n / t:.2%}）" if t else "无评价"

        lines = []
        for l, label in enumerate(["准时或提前", "延迟"]):
            n, t = a.get((l, 0), (0, 0))
            b, u = a.get((l, 1), (0, 0))
            lines.append(
                f"{label}组有 {u} 条在签收前评价。全部差评 {rate(n + b, t + u)}，仅签收后 {rate(n, t)}。"
            )
        return done(
            (m or "全期")
            + " 首单评价，一至二星为差评。\n"
            + "\n".join(lines)
            + "\n两种口径的评价人群不同，不能解释为服务改善。"
        )
    if len(keys) > 1:
        return clarify("请一次选择一个指标。销售额诊断会自动比较订单量和客单价。")
    w = re.search(r"(\d+)\s*天", q)
    if w and w[1] not in ("30", "60", "90"):
        return clarify("可选 30、60 或 90 天。")
    d = (
        "品类"
        if re.search("品类|类目", q)
        else "州"
        if "州" in q
        else st.get("d", "州")
    )
    if "品类" in q and "州" in q and not re.search("原因|为什么|分析|拆解", q):
        return clarify("一次选一个分组，或输入“分析销售额”查看两种分组。")
    k = (
        keys[0]
        if keys
        else st.get("k")
        if (
            dates
            or w
            or re.search("当月|按|换|上月|下月|个月|为什么|原因|呢|州|品类|环比", q)
        )
        else None
    )
    if not k:
        return clarify("请指定指标，例如销售额或订单量。")
    st.update(k=k, d=d)
    if k == "复购率":
        if (
            w
            or "签收" in q
            or "首单" in q
            or (not keys and st.get("window") and "当月" not in q)
        ):
            n = int(w[1]) if w else st.get("window")
            if not n:
                return clarify("请指定首单签收后 30、60 或 90 天。")
            st["window"] = n
            sql = (
                f"select late,sum(rep{n}_sum),sum(rep{n}_count) from cohort"
                + (" where month=?" if m else "")
                + " group by late"
            )
            p = (m,) if m else ()
            rows = core.db.execute(sql, p).fetchall()
            z["sql"] = [sql + str(p)]
            z["steps"] = [
                "按首单购买月分组",
                "剔除观察不足用户",
                "按延迟状态计算复购率",
            ]
            if not sum(r[2] for r in rows):
                return clarify(
                    "该月无完整观察样本。请改用更早月份或输入“全期首单90天复购率”。"
                )
            return done(
                (m or "全期")
                + f" 首单签收后 {n} 天复购率\n"
                + "\n".join(
                    ("延迟" if l else "准时或提前") + f"　{x}/{t}（{x / t:.2%}）"
                    for l, x, t in rows
                    if t
                )
                + "\n只描述关联。全期六项复购检验校正后均未达 5% 显著性标准。"
            )
        if "当月" not in q and "月内" not in q and not st.get("monthly"):
            return clarify(
                "想看当月买两次及以上的买家占比，还是首单签收后复购？回复“当月”或“90天”。"
            )
        st["monthly"] = True
    st.pop("window", None)
    if not m:
        return clarify("请给出月份，例如 2018年6月。")
    if m == core.months[0]:
        return clarify("2017年1月仅作比较基期。可查询 2017年2月至2018年8月。")
    if d == "品类" and k not in ("销售额", "运费", "件数"):
        if "品类" in q or "类目" in q:
            return clarify("跨品类会重复统计。请改按州，或改查销售额、运费、件数。")
        d = st["d"] = "州"

    def fetch(k, d):
        r = core.query(m, k, d)
        z["sql"] += r["sql"]
        return r

    r = fetch(k, d)
    x, y = r["a"], r["b"]
    z["value"] = y
    z["steps"] = ["查询指标口径", "对照上月", "核对分组"]
    delta = (
        f"{y - x:+.2f} 个百分点"
        if k.endswith("率")
        else f"{y / x - 1:+.2%}"
        if x
        else "上月为零"
    )
    lines = [f"{m} {k}　{fmt(k, y)}　环比 {delta}", f"上月 {fmt(k, x)}。" + defs[k]]
    zh = {
        "watches_gifts": "手表与礼品",
        "garden_tools": "园艺工具",
        "sports_leisure": "运动休闲",
        "health_beauty": "健康美容",
        "furniture_decor": "家具装饰",
        "bed_bath_table": "床品卫浴",
    }

    def group(r):
        rows = (
            [i for i in r["rows"] if i[3] * (y - x) > 0][:3]
            if r["add"]
            else r["rows"][:3]
        )
        lines.append(
            r["d"]
            + ("同向变动较大" if r["add"] else "绝对变动较大")
            + "（本月减上月）　"
            + "、".join(
                zh.get(i, i)
                + " "
                + (f"{v:+.2f}个百分点" if k.endswith("率") else fmt(k, v))
                for i, a, b, v in rows
            )
        )

    if k == "销售额" and re.search(
        "为什么|归因|分析|原因|下滑|下降|增长|拆解|诊断|怎么回事", q
    ):
        z["steps"] += ["订单量与客单价分解", "三因素交叉验证", "分别下钻品类和州"]
        o = fetch("订单量", "州")
        u = fetch("买家数", "州")
        a, b = o["a"], o["b"]
        parts = [(b - a) * (x / a + y / b) / 2, (y / b - x / a) * (a + b) / 2]
        tri = decomp([u["a"], a / u["a"], x / a], [u["b"], b / u["b"], y / b])
        if any(not math.isclose(sum(t), y - x, abs_tol=0.001) for t in [parts, tri]):
            raise ArithmeticError()
        z["parts"] = parts
        lines += [
            f"实际变化 R$ {y - x:+,.2f}。订单量 {a} → {b}，客单价 {x / a:.2f} → {y / b:.2f}。",
            f"两因素贡献（R$）　订单量 {parts[0]:+,.2f}，客单价 {parts[1]:+,.2f}。",
            f"三因素贡献（R$）　人数 {tri[0]:+,.2f}，频次 {tri[1]:+,.2f}，客单价 {tri[2]:+,.2f}。",
        ]
        for dim in ["品类", "州"]:
            group(r if dim == d else fetch(k, dim))
        lines += [
            "两套分解、品类与地区不可相加。优先核查上述品类的库存、访问量和下单转化。现有订单无法判断缺货或流量变化。"
        ]
    else:
        group(r)
    if m == "2018-08":
        lines.append("数据尾月，送达记录可能不完整。")
    return done("\n".join(lines))
