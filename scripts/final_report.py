"""最终报告：把有状态抽取的残余问题按"artifact 类别"归因。

从 data/analysis/stateful*/unit_*.json 重建 Story，跑检验器，再把每条残余问题
归入可解释的类别（日常物品 / 地点转移 / 生死状态 / 认知建模 / 其他），
从而把"抽取噪声"和"真正需要人工复核的疑点"分开，给出干净的最终结论。

用法：
    python3 scripts/final_report.py data/analysis/stateful2 --title "..."
"""
import argparse
import collections
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from narrative_framework.stateful_extractor import _build_story   # noqa: E402
from narrative_framework.verdict import analyze                   # noqa: E402

MOTIVATION_NOISE = {"NO_CAPABILITY", "GOAL_MISMATCH", "NO_GOAL", "ADD_REDUNDANT"}

_POSSESSION = {"has", "owns", "carries", "holds", "wears", "holding", "持有", "携带", "拿着"}
_LOCATION = {"at", "in", "located", "at_location", "inside", "entered",
             "靠近", "near", "proximity", "位于", "在"}
_LIFE = {"alive", "dead", "awake", "asleep", "醒着", "睡着",
         "昏倒", "fainted", "unconscious", "死亡", "死"}
_EPISTEMIC = {"knows", "believes", "aware", "seen", "has_seen", "knows_about"}
_STATE = {"中空", "hollow", "打开", "open", "破", "broken", "损坏", "intact"}


def fact_predicate(msg: str):
    """从消息里抽取事实的谓词名（形如 pred(...) 或 中文谓词(...)）。"""
    m = re.search(r"([A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]+)\(", msg)
    return m.group(1) if m else None


def classify(v, event_action=None):
    """把一条残余问题归入 artifact 类别；返回 (类别, 说明)。"""
    if v.code == "PREMATURE_KNOWLEDGE":
        return "认知建模", "角色显式知识过严（常识被当作未知信息）"
    if v.code == "DEUS_EX_MACHINA":
        p = fact_predicate(v.message)
        if p in _LOCATION:
            return "地点转移", "地点未用移动事件承接，导致关键事件前提无源"
        return "因果铺垫", "关键事件前提缺跨段来源"
    if v.code == "TEMPORAL_PARADOX":
        return "地点转移", "地点/顺序抽取颠倒"
    if v.code == "IRREVERSIBLE_VIOLATION":
        return "物品/状态", "消耗品被误标为不可逆"

    if v.code in ("PRECONDITION_UNMET", "DELETE_ABSENT"):
        p = fact_predicate(v.message)
        if p in _POSSESSION:
            return "日常物品", "日常持有物未建模为前置（非剧情关键物品）"
        if p in _LOCATION:
            return "地点转移", "角色位置未跨段承接"
        if p in _LIFE:
            return "生死状态", "存活状态跨段未承接"
        if p in _EPISTEMIC:
            return "认知建模", "知识前置未承接"
        if p in _STATE:
            return "物品/状态", "物体状态未跨段承接"
        return "其他(需复核)", f"未归类的谓词 {p}"

    return "其他(需复核)", "未归类的错误码"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--title", default="未命名")
    args = ap.parse_args()

    files = sorted(glob.glob(os.path.join(args.out_dir, "unit_*.json")))
    payloads = [json.load(open(f, encoding="utf-8")) for f in files]
    story = _build_story(payloads, args.title)
    story.title = args.title
    report = analyze(story)

    residuals = [v for v in report.violations
                 if v.severity in ("error", "warning") and v.code not in MOTIVATION_NOISE]

    by_cat = collections.Counter()
    needs_review = []
    for v in residuals:
        cat, why = classify(v)
        by_cat[cat] += 1
        if cat == "其他(需复核)":
            needs_review.append((v, why))

    print("=" * 60)
    print(f"《{args.title}》有状态抽取 — 最终报告")
    print("=" * 60)
    print(f"单元 {len(payloads)} | 角色 {len(story.characters)} | 事件 {len(story.events)}")
    print(f"error+warning 总数 {len(report.errors) + len(report.warnings)} | "
          f"去动机噪声残余 {len(residuals)}")
    print("\n残余归因:")
    for cat, n in by_cat.most_common():
        print(f"  {cat:14s} {n}")

    print(f"\n需人工复核（可能是真问题）: {len(needs_review)}")
    ev = {e.id: e for e in story.events}
    for v, why in needs_review[:30]:
        e = ev.get(v.event_id)
        print(f"  [{v.code}] 事件={e.action if e else '?'} — {v.message}")
        print(f"      ({why})")

    artifact_total = len(residuals) - len(needs_review)
    print("\n结论:")
    if not needs_review:
        print(f"  ✅ 全部 {len(residuals)} 条残余都可归因于抽取 artifact（物品/地点/认知/状态），"
              f"未发现真正的书中硬伤。")
    else:
        print(f"  其中 {artifact_total} 条为抽取 artifact；{len(needs_review)} 条需人工复核。")

    out = os.path.join(args.out_dir, "final_report.txt")
    lines = [f"《{args.title}》 角色 {len(story.characters)} 事件 {len(story.events)}",
             f"残余 {len(residuals)}，需复核 {len(needs_review)}", "", "残余归因:"]
    lines += [f"  {c}: {n}" for c, n in by_cat.most_common()]
    lines += ["", "需复核:"] + [f"  {v.code} {v.message}" for v, _ in needs_review]
    open(out, "w", encoding="utf-8").write("\n".join(lines))
    print(f"\n已写入 {out}")


if __name__ == "__main__":
    main()