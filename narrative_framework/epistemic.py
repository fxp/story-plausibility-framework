"""认知合理性检验器（Epistemic Checker）—— 对应 FRAN 第 4 层 ④。

基于认知逻辑的直觉（K(p, φ) 算子）检验角色是否"知道不该知道的信息"：
    事件声明了 knowledge（执行该行动所依赖的信息），若执行者在行动那一刻
    的认知状态里并不包含这些事实，即为"过早知悉"（信息缺口）。

这是悬疑/推理小说中最常见的硬伤：角色做出了只有读者（全知视角）才知道
的信息才能支撑的行为。

严重级别：knowledge 不满足 -> warning（信息缺口）。
"""
from __future__ import annotations

from .kb import NarrativeKB
from .model import Report, Story, Violation


def check(story: Story) -> Report:
    kb = NarrativeKB(story)
    report = Report()

    for i, step in enumerate(kb.steps):
        e = step.event
        if e.actor is None or not e.knowledge:
            continue

        for f in e.knowledge:
            if not kb.knows(e.actor, f, before_step=i):
                report.violations.append(
                    Violation("warning", "epistemic", "PREMATURE_KNOWLEDGE",
                              f"角色「{e.actor}」在行动「{e.action}」时依赖了尚未获知的信息 {f}",
                              event_id=e.id)
                )

    return report
