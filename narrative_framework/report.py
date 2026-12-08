"""一站式分析入口与残余归因（供 Web App 与 CLI 共用）。

    run_analysis(text, config, mode=...) -> dict   文本 -> 抽取 -> 检验 -> 报告字典

报告字典适合直接 JSON 序列化给前端：
    {
      "title", "mode",
      "stats": {"characters", "events", "violations", "errors", "warnings"},
      "violations": [{severity, code, message, event_id, confidence}],
      "residuals": {类别: 数量},
      "needs_review": [{code, message, event_id, event_action}],
      "conclusion": "..." ,
      "artifact_only": bool
    }
"""
from __future__ import annotations

import re
from typing import Optional

from . import llm_extractor, stateful_extractor
from .verdict import analyze

MOTIVATION_NOISE = {"NO_CAPABILITY", "GOAL_MISMATCH", "NO_GOAL", "ADD_REDUNDANT"}

_POSSESSION = {"has", "owns", "carries", "holds", "wears", "holding", "持有", "携带", "拿着"}
_LOCATION = {"at", "in", "located", "at_location", "inside", "entered",
             "靠近", "near", "proximity", "位于", "在"}
_LIFE = {"alive", "dead", "awake", "asleep", "醒着", "睡着",
         "昏倒", "fainted", "unconscious", "死亡", "死"}
_EPISTEMIC = {"knows", "believes", "aware", "seen", "has_seen", "knows_about"}
_STATE = {"中空", "hollow", "打开", "open", "破", "broken", "损坏", "intact"}


def fact_predicate(msg: str) -> Optional[str]:
    m = re.search(r"([A-Za-z_][A-Za-z0-9_]*|[\u4e00-\u9fff]+)\(", msg)
    return m.group(1) if m else None


def classify(v) -> str:
    """把一条残余问题归入 artifact 类别（或"其他(需复核)"）。"""
    if v.code == "PREMATURE_KNOWLEDGE":
        return "认知建模"
    if v.code == "DEUS_EX_MACHINA":
        return "地点转移" if fact_predicate(v.message) in _LOCATION else "因果铺垫"
    if v.code == "TEMPORAL_PARADOX":
        return "地点转移"
    if v.code == "IRREVERSIBLE_VIOLATION":
        return "物品/状态"
    if v.code in ("PRECONDITION_UNMET", "DELETE_ABSENT"):
        p = fact_predicate(v.message)
        if p in _POSSESSION:
            return "日常物品"
        if p in _LOCATION:
            return "地点转移"
        if p in _LIFE:
            return "生死状态"
        if p in _EPISTEMIC:
            return "认知建模"
        if p in _STATE:
            return "物品/状态"
        return "其他(需复核)"
    return "其他(需复核)"


def test_llm(config: llm_extractor.LLMConfig) -> str:
    """用一次极小调用验证 LLM 配置是否可用，返回模型回复文本。"""
    return llm_extractor.chat(
        [{"role": "user", "content": "只回复两个字：正常"}],
        json_mode=False, max_tokens=50, config=config,
    )


def run_analysis(text: str, config: Optional[llm_extractor.LLMConfig] = None,
                 mode: str = "auto", max_chars: int = 8000,
                 title: str = "未命名", on_progress=None) -> dict:
    """完整分析：抽取 -> 检验 -> 归因报告。

    mode: "single"(单次)/"stateful"(有状态分块)/"auto"(短文本单次, 长文本有状态)。
    """
    text = text.strip()
    if not text:
        raise ValueError("输入文本为空")

    if mode == "auto":
        mode = "single" if len(text) <= max_chars else "stateful"

    if mode == "single":
        story = llm_extractor.extract_story(text, config=config)
    else:
        story = stateful_extractor.stateful_extract(
            text, config=config, max_chars=max_chars, title=title,
            progress=False, on_progress=on_progress,
        )
    story.title = title
    report = analyze(story)
    return build_report(story, report, mode)


def build_report(story, report, mode: str = "auto") -> dict:
    residuals = [v for v in report.violations
                 if v.severity in ("error", "warning") and v.code not in MOTIVATION_NOISE]

    categories: dict[str, int] = {}
    needs_review = []
    ev = {e.id: e for e in story.events}
    for v in residuals:
        cat = classify(v)
        categories[cat] = categories.get(cat, 0) + 1
        if cat == "其他(需复核)":
            e = ev.get(v.event_id)
            needs_review.append({
                "code": v.code, "message": v.message, "event_id": v.event_id,
                "event_action": e.action if e else None,
            })

    artifact_only = not needs_review
    if not report.errors and not report.warnings:
        conclusion = "✅ 完全自洽：未发现任何硬伤或警告。"
    elif not report.errors and artifact_only:
        conclusion = (f"✅ 无逻辑硬伤；{len(residuals)} 条残余均可归因于抽取 artifact"
                      f"（地点/物品/认知/状态），未发现真实问题。")
    elif not report.errors:
        conclusion = f"⚠️ 无硬伤；{len(needs_review)} 条疑点需人工复核。"
    else:
        tail = f"，另有 {len(needs_review)} 条疑点需复核。" if needs_review else "。"
        conclusion = f"❌ 存在 {len(report.errors)} 处逻辑硬伤" + tail

    return {
        "title": getattr(story, "title", "未命名"),
        "mode": mode,
        "stats": {
            "characters": len(story.characters),
            "events": len(story.events),
            "violations": len(report.violations),
            "errors": len(report.errors),
            "warnings": len(report.warnings),
            "residuals": len(residuals),
        },
        "violations": [
            {"severity": v.severity, "code": v.code, "message": v.message,
             "event_id": v.event_id, "confidence": round(v.confidence, 3)}
            for v in report.violations
        ],
        "residuals": categories,
        "needs_review": needs_review,
        "artifact_only": artifact_only,
        "conclusion": conclusion,
    }