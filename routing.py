"""Local retrieval, bounded planning and SQL-backed reporting."""

import json, math, urllib.request
from collections import Counter
from queries import defs, metrics_in

docs = {
    **defs,
    "拆解": "销售额变化、增长、下降、归因。比较订单量和客单价，再看买家数和频次。",
    "品类": "按商品行计算品类变化，混合订单分摊。州和品类不能相加。",
    "差评": "一至二星为差评。签收前后分别看，观察关联不能证明因果。",
    "边界": "没有商品成本、流量、广告、退款数据，不能判断利润、转化或真实原因。",
}


def grams(s):
    return Counter(s[i : i + j] for j in (1, 2) for i in range(len(s) - j + 1))


vectors = {k: grams(k + " " + v) for k, v in docs.items()}
idf = {
    t: 1 + math.log((1 + len(docs)) / (1 + sum(t in d for d in vectors.values())))
    for t in set().union(*vectors.values())
}


def dot(a, b):
    return sum(v * b.get(k, 0) * idf.get(k, 1) ** 2 for k, v in a.items())


def retrieve(q):
    hits = metrics_in(q)
    a = grams(q + "".join(hits))

    def score(k):
        b = vectors[k]
        return (2 if k in hits or k in q else 0) + dot(a, b) / math.sqrt(
            max(1, dot(a, a) * dot(b, b))
        )

    return [
        (k, docs[k]) for k in sorted(docs, key=score, reverse=True)[:4] if score(k) > 0
    ]


def live(name, key):
    def request(ctx):
        body = dict(
            model=name,
            thinking={"type": "disabled"},
            response_format={"type": "json_object"},
            max_tokens=384,
            messages=[
                dict(
                    role="system",
                    content='只返回 JSON 对象 {"tool":"下一步工具名"}。仅从可用工具选一个。先查总额，根据已执行结果决定下一步。需要解释变化时优先拆解。禁止生成数字、SQL、其他字段。',
                ),
                dict(role="user", content=ctx),
            ],
        )
        req = urllib.request.Request(
            "https://api.deepseek.com/chat/completions",
            data=json.dumps(body).encode(),
            headers={
                "Content-Type": "application/json",
                "Authorization": "Bearer " + key,
            },
        )
        with urllib.request.urlopen(req, timeout=45) as res:
            data = json.load(res)
        c = data["choices"][0]
        if c["finish_reason"] != "stop":
            raise ValueError("模型输出未完成")
        return json.loads(c["message"]["content"]), data.get("usage", {}).get(
            "total_tokens", 0
        )

    return request
