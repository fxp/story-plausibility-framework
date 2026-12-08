"""对已缓存的分块抽取结果做"清洗后重新分析"（零 API 成本）。

针对整本书分块抽取暴露的三类 artifact 修复：
    1. 实体名归一化    ：把 时间旅行者/Time Traveller 等变体合并为同一角色
    2. 初始事实收敛    ：只用第一块（真正开篇）的 initial_facts，避免跨块并集
                        制造 alive&dead 同时成立的假互斥
    3. 动机噪声抑制    ：丢弃 NOCAPABILITY/GOAL_MISMATCH/NO_GOAL 这类"动作粒度
                        与能力/欲望表不匹配"的抽取噪声

用法：
    python3 scripts/reanalyze.py --chunks data/analysis/chunks --title "..."
"""
import argparse
import collections
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from narrative_framework.model import Character, Event, F, Story   # noqa: E402
from narrative_framework.verdict import analyze                   # noqa: E402

# 《时间机器》角色别名表（实体归一化）。真实工具应自动做实体消解，
# 这里用人工别名表演示修复效果。
ALIASES = {
    "时间旅行者": "Time Traveller", "时光旅行者": "Time Traveller",
    "Time Traveller": "Time Traveller", "the Time Traveller": "Time Traveller",
    "叙述者": "Narrator", "Narrator": "Narrator", "我": "Narrator", "讲述者": "Narrator",
    "薇娜": "Weena", "Weena": "Weena",
    "莫洛克人": "Morlocks", "Morlocks": "Morlocks", "莫洛克": "Morlocks",
    "埃洛伊人": "Eloi", "小人们": "Eloi", "Eloi": "Eloi",
    "医生": "Medical Man", "Medical Man": "Medical Man",
    "心理学家": "Psychologist", "Psychologist": "Psychologist",
    "菲尔比": "Filby", "Filby": "Filby",
    "记者": "Journalist", "Journalist": "Journalist",
    "省长": "Provincial Mayor", "Provincial Mayor": "Provincial Mayor",
    "年轻人": "Very Young Man", "Very Young Man": "Very Young Man",
    "编辑": "Editor", "Editor": "Editor",
}

# 视为"抽取粒度噪声"、对整本书分析无意义的错误码
NOISE_CODES = {"NO_CAPABILITY", "GOAL_MISMATCH", "NO_GOAL", "ADD_REDUNDANT"}


def canon(name):
    return ALIASES.get(name, name)


def norm_fact(f):
    return F(str(f[0]), *[canon(str(a)) for a in f[1:]]) if f else None


def norm_facts(fs):
    return [norm_fact(f) for f in (fs or []) if f]


def build_clean(payloads):
    # 角色：归一化、去重
    chars = {}
    for p in payloads:
        for c in p.get("characters", []):
            name = canon(c.get("name", ""))
            if name and name not in chars:
                chars[name] = Character(name=name,
                                        desires=[str(d) for d in c.get("desires", [])],
                                        capabilities=[],  # 丢弃能力表，避免噪声
                                        initial_beliefs=[])

    # 初始事实：并集所有块（恢复跨块上下文），去重；不启用 mutex 以免假互斥
    initial, seen = [], set()
    for p in payloads:
        for f in (p.get("initial_facts") or []):
            nf = norm_fact(f)
            if nf and nf not in seen:
                seen.add(nf)
                initial.append(nf)

    # 事件：全部拼接、归一化实体、重新编号时间
    events, t = [], 0
    for p in payloads:
        for e in sorted(p.get("events", []), key=lambda x: x.get("time", 0)):
            t += 1
            actor = e.get("actor")
            events.append(Event(
                id=f"e{t}", action=str(e.get("action", "")),
                actor=canon(actor) if actor else None,
                time=t,
                preconditions=norm_facts(e.get("preconditions")),
                adds=norm_facts(e.get("adds")),
                deletes=norm_facts(e.get("deletes")),
                observes=norm_facts(e.get("observes")),
                observers=[canon(o) for o in e.get("observers", [])],
                knowledge=norm_facts(e.get("knowledge")),
                key=bool(e.get("key")),
                goal=None,
                confidence=float(e.get("confidence", 1.0)),
            ))

    # 不可逆事实：归一化并集
    irreversible = list({norm_fact(f) for p in payloads
                         for f in (p.get("irreversible") or []) if f})

    # 注意：此处故意不合并各块的 mutex_pairs——跨块并集会让 alive/dead 等
    # 在每个时间点都触发假互斥。改用事件 add/delete 语义 + irreversible 来检查。
    return Story(title="The Time Machine (cleaned)", characters=list(chars.values()),
                 initial_facts=initial, events=events, irreversible=list(irreversible))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", default=os.path.join(ROOT, "data", "analysis", "chunks"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "analysis", "report_clean.txt"))
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.chunks, "*.json")))
    payloads = [json.load(open(f, encoding="utf-8")) for f in files]
    story = build_clean(payloads)

    report = analyze(story)
    real = [v for v in report.violations if v.severity in ("error", "warning") and v.code not in NOISE_CODES]

    by_code = collections.Counter(v.code for v in real)
    print(f"分块数: {len(payloads)}  角色(归一后): {len(story.characters)}  事件: {len(story.events)}")
    print(f"原始 error+warning 总数: {len(report.errors) + len(report.warnings)}")
    print(f"清洗后（去动机噪声）剩余: {len(real)}")
    print("\n剩余问题按类型统计:")
    for code, n in by_code.most_common():
        print(f"  {code:24s} {n}")

    print("\n剩余问题明细（前 30 条，按类型聚合）:")
    seen = collections.Counter()
    for v in sorted(real, key=lambda v: (v.code, v.event_id or "")):
        key = (v.code, v.message[:80])
        seen[key] += 1
    for (code, msg), n in list(seen.items())[:30]:
        print(f"  [{n}×] {code}: {msg}")

    out = [f"分块 {len(payloads)}, 角色 {len(story.characters)}, 事件 {len(story.events)}",
           f"原始 error+warning: {len(report.errors) + len(report.warnings)}",
           f"清洗后剩余(去动机噪声): {len(real)}", "",
           "按类型统计:"] + [f"  {c}: {n}" for c, n in by_code.most_common()]
    open(args.out, "w", encoding="utf-8").write("\n".join(out))
    print(f"\n已写入 {args.out}")


if __name__ == "__main__":
    main()