from routing import retrieve
from queries import ask, core, metrics_in, decomp
import re, json


def execute(q, state=None, planner=None):
    state = dict(state or {})
    kb = retrieve(q)

    def stop(msg, status="clarify"):
        return dict(
            text=msg,
            status=status,
            state=state,
            steps=[],
            sql=[],
            evidence=kb,
            tokens=0,
        )

    if re.search(
        "利润|毛利|广告|曝光|成本|流量|转化|退款|预测|同比|取消|季度|只看|仅看|排除|城市|卖家|店铺|指定|[A-Za-z]{2}州|圣保罗|分渠道|按渠道|按天|库存|净收入",
        q,
        re.I,
    ):
        return stop("当前数据无法回答这项查询。", "blocked")
    if (
        re.search(r"\d月.{0,6}\d+月|\d月\d+日", q)
        or len(re.findall(r"20\d\d[年/-]\d+", q)) > 1
    ):
        return stop("请提供单月，以前一个月为比较基期。")
    keys = metrics_in(q)
    if len(keys) > 1:
        return stop("请选一个指标。")
    sales = keys == ["销售额"] or (
        not keys
        and state.get("k") == "销售额"
        and re.search("呢|品类|按州|拆解|原因|为什么|地区", q)
    )
    if (
        not sales
        or re.search("怎么算|定义|口径", q)
        or ("是什么" in q and "原因" not in q)
    ):
        r = ask(q, state)
        r.update(evidence=kb, tokens=0)
        return r
    m = state.get("m")
    match = re.search(r"(20\d\d)[年/-](\d+)", q)
    if match:
        m = match[1] + "-" + match[2].zfill(2)
    elif re.search("上个月|下个月|上月呢|下月呢", q):
        if m not in core.months:
            return stop("先给出基准月份。")
        i = core.months.index(m) + (1 if "下" in q else -1)
        m = core.months[i] if 0 <= i < len(core.months) else None
    elif a := re.search(r"(\d+)月", q):
        if m:
            m = m[:5] + a[1].zfill(2)
    if m not in core.months[1:]:
        state["k"] = "销售额"
        return stop("请指定 2017年2月至2018年8月的月份。")
    old = core.months[core.months.index(m) - 1]
    required = []
    if re.search("拆解|因素|贡献度|归因|为什么|原因|诊断|下滑|增长|下降", q):
        required.append("拆解")
    if re.search("品类|类别|类目|商品大类|商品组|商品分类|选品", q):
        required.append("品类")
    if re.search("州|地区|区域|哪些地方|地理分布|省份|各省|大区", q):
        required.append("州")
    broad = bool(re.search("综合|全面|完整", q))
    if broad:
        required = ["拆解", "品类", "州"]
    flexible = (
        required == ["拆解"]
        and not re.search("只拆解|仅拆解|只分解|只想知道|只需|即可", q)
        and bool(re.search("原因|为什么|诊断|归因", q))
    )
    if "分析" in q and not required:
        required = ["拆解"]
        flexible = True
    state.update(m=m, k="销售额", d="品类" if "品类" in required else "州")
    sql = []
    tokens = 0
    obs = {}
    parts = []
    trace = []

    def read(s):
        sql.append(s + " " + str((old, m)))
        return core.db.execute(s, (old, m)).fetchall()

    cond = " where status='delivered' and m in (?,?) "
    rows = read("select m,sum(sales)/100.0 from facts" + cond + "group by m order by m")
    (_, x), (_, y) = rows
    delta = y - x
    obs["销售额"] = (
        f"{m} 商品销售额 R$ {y:,.2f}，上月 R$ {x:,.2f}。实际变化 {delta:+,.2f}（{y / x - 1:+.2%}）。"
    )
    if ("下降" in q and delta > 0) or ("增长" in q and delta < 0):
        obs["销售额"] += "实际走势与问题中的假设相反。"
    for i in range(3):
        missing = [t for t in required if t not in obs]
        choices = missing or (
            ["结束"] + [t for t in ["品类", "州"] if t not in obs]
            if flexible
            else ["结束"]
        )
        if planner and not missing and len(choices) > 1:
            ctx = json.dumps(
                dict(
                    问题=q,
                    月份=m,
                    口径=kb,
                    执行结果=obs,
                    可用工具=choices,
                    停止标准="已有证据够回答时选结束，需要细分时选择对应维度。",
                ),
                ensure_ascii=False,
            )
            response, t = planner(ctx)
            tokens += t or 0
            if (
                not isinstance(response, dict)
                or set(response) != {"tool"}
                or response["tool"] not in choices
            ):
                raise ValueError("无效工具或提前结束")
            tool = response["tool"]
            source = "模型"
        else:
            tool = choices[0]
            source = "规则"
            if not missing and flexible and len(obs) == 2 and abs(delta / x) >= 0.1:
                tool = "品类"
        trace.append((source, tool))
        if tool == "结束":
            break
        if tool == "拆解":
            (_, a, u), (_, b, v) = read(
                "select m,count(*),count(distinct buyer) from facts"
                + cond
                + "group by m order by m"
            )
            parts = [(b - a) * (x / a + y / b) / 2, (y / b - x / a) * (a + b) / 2]
            tri = decomp([u, a / u, x / a], [v, b / v, y / b])
            if any(abs(sum(ps) - delta) > 0.005 for ps in (parts, tri)):
                raise ArithmeticError("分解不平")
            obs[tool] = (
                f"订单量 {a:,} → {b:,}，客单价 {x / a:.2f} → {y / b:.2f}。两因素贡献（R$）订单量 {parts[0]:+,.2f}，客单价 {parts[1]:+,.2f}。三因素贡献（R$）人数 {tri[0]:+,.2f}，频次 {tri[1]:+,.2f}，客单价 {tri[2]:+,.2f}。"
            )
        else:
            s = (
                "select m,category,sum(price) from facts join items using(id)"
                if tool == "品类"
                else "select m,state,sum(sales) from facts"
            )
            groups = {}
            for period, k, cents in read(s + cond + "group by 1,2"):
                groups[k] = groups.get(k, 0) + cents * (1 if period == m else -1)
            if sum(groups.values()) != round(delta * 100):
                raise ArithmeticError("分组不平")
            obs[tool] = (
                tool
                + "同向变化前三（R$）　"
                + "、".join(
                    f"{k} {v / 100:+,.2f}"
                    for k, v in sorted(groups.items(), key=lambda p: -abs(p[1]))
                    if v * delta > 0
                ).split("　")[0]
            )
            obs[tool] = "、".join(obs[tool].split("、")[:3])
    if set(required) - obs.keys():
        raise ValueError("缺少必需步骤")
    text = (
        "\n".join(obs.values())
        + "\n按下单月统计已送达商品额，不含运费。各维度不可相加，不能据此认定因果。"
    )
    if m == "2018-08":
        text += "末月可能截尾。"
    return dict(
        status="ok",
        state=state,
        value=y,
        text=text,
        steps=list(obs),
        sql=sql,
        parts=parts,
        tokens=tokens,
        evidence=kb,
        trace=trace,
    )


def run(q, state=None, planner=None):
    calls = 0
    usage = 0

    def choose(ctx):
        nonlocal calls, usage
        calls += 1
        if calls > 2:
            raise ValueError("budget")
        ans, t = planner(ctx)
        usage += t or 0
        return ans, t

    err = ""
    try:
        r = execute(q, state, choose if planner else None)
    except Exception as e:
        if not calls:
            raise
        err = type(e).__name__ + str(getattr(e, "code", ""))
        r = execute(q, state)
        r["text"] = "模型调用或校验失败，以下为规则重算。" + err + "\n" + r["text"]
    r.update(calls=calls, tokens=usage, fallback=err)
    return r
