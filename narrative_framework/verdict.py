"""判定层（Verdict Layer）—— 对应 FRAN 第 5 层。

汇总四个检验器（一致性 / 因果 / 动机 / 认知）的结果，按严重级别排序，
输出统一的合理性报告与最终结论。

最终结论逻辑：
    - 有 error            -> 不自洽（存在硬伤）
    - 无 error 有 warning  -> 自洽但不够合理（铺垫/动机/信息缺口）
    - 无 error 无 warning  -> 完全自洽且合理
"""
from __future__ import annotations

from . import causality, consistency, epistemic, motivation, ontology_check, z3check
from .model import Report, Story

# 严重级别排序（用于展示）
_ORDER = {"error": 0, "warning": 1, "info": 2}


def analyze(story: Story) -> Report:
    """对完整故事运行全部检验器，返回聚合报告。

    同时把事件抽取置信度传播到对应的 Violation：若某事件是低置信度抽取的，
    其引发的问题也被视为低置信（供概率化判定使用）。
    """
    parts = [
        consistency.check(story),
        causality.check(story),
        motivation.check(story),
        epistemic.check(story),
        z3check.check(story),
        ontology_check.check(story),
    ]
    violations = [v for r in parts for v in r.violations]
    _propagate_confidence(violations, story)
    violations.sort(key=lambda v: (_ORDER[v.severity], v.checker, v.event_id or ""))
    return Report(violations)


def _propagate_confidence(violations: list, story: Story) -> None:
    """把事件置信度传播到关联的 Violation（取两者较小值）。"""
    event_conf = {e.id: e.confidence for e in story.events}
    for v in violations:
        if v.event_id and v.event_id in event_conf:
            v.confidence = min(v.confidence, event_conf[v.event_id])


def verdict(story: Story) -> str:
    report = analyze(story)
    header = f"《{story.title}》合理性分析结果\n" + "=" * 40
    if report.is_plausible:
        conclusion = "✅ 完全自洽且合理：未发现硬伤、铺垫不足、动机缺口或信息缺口。"
    elif report.is_consistent:
        conclusion = "⚠️ 逻辑自洽（无硬伤），但存在铺垫/动机/信息层面的缺口。"
    else:
        conclusion = "❌ 不自洽：存在逻辑硬伤，剧情存在内在矛盾或不可能的动作。"
    return f"{header}\n{conclusion}\n\n{report.render()}"


def probabilistic_verdict(story: Story, high: float = 0.8, low: float = 0.3) -> dict:
    """概率化判定：用模糊/可能度语义而非硬阈值评估"剧情是否自洽"。

    每个硬伤(或警告)的置信度来自其关联事件的抽取置信度（NLP 噪声）。
    "不一致度"取所有问题置信度的最大值（模糊或 OR），"合理度"= 1 - 不一致度。

    返回 dict：
        - errors / warnings: [(Violation, confidence), ...]（按置信度降序）
        - inconsistency: 不一致度（0~1）
        - plausibility:  合理度（0~1）
        - verdict:       'consistent' | 'uncertain' | 'inconsistent'
    """
    report = analyze(story)
    issues = report.errors + report.warnings  # 硬伤与警告都参与
    issues = sorted(issues, key=lambda v: -v.confidence)

    inconsistency = max((v.confidence for v in issues), default=0.0)

    if inconsistency >= high:
        verdict_kind = "inconsistent"
        text = "❌ 很可能不自洽（高置信硬伤）"
    elif inconsistency >= low:
        verdict_kind = "uncertain"
        text = "⚠️ 结果不确定（中置信问题，可能源于抽取噪声）"
    else:
        verdict_kind = "consistent"
        text = "✅ 大概率自洽（无显著问题，或仅为低置信噪声）"

    return {
        "issues": [(v, v.confidence) for v in issues],
        "inconsistency": round(inconsistency, 3),
        "plausibility": round(1.0 - inconsistency, 3),
        "verdict": verdict_kind,
        "text": text,
    }


def render_probabilistic(story: Story) -> str:
    """概率化判定的人类可读输出。"""
    res = probabilistic_verdict(story)
    lines = [f"《{story.title}》概率化合理性判定", "=" * 40,
             f"不一致度 = {res['inconsistency']:.3f}，合理度 = {res['plausibility']:.3f}",
             res["text"]]
    if res["issues"]:
        lines.append("")
        lines.append("按置信度排序的问题：")
        for v, c in res["issues"]:
            tag = {"error": "硬伤", "warning": "警告"}[v.severity]
            lines.append(f"  [{c:.2f}] {tag} {v.code}: {v.message}")
    return "\n".join(lines)
