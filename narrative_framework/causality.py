"""因果充分性检验器（Causality Checker）—— 对应 FRAN 第 4 层 ②。

检验每个事件的前置条件是否有"叙事来源"（铺垫）：
    - 初始事实            -> 世界设定，视为合理前提
    - 由先前事件添加的事实 -> 有铺垫，合理
    - 无法追溯到任何来源   -> 铺垫不足（对关键事件即"机械降神 / deus ex machina"）

输出：
    - 关键事件有未来源前置 -> warning（DEUS_EX_MACHINA）
    - 普通事件有未来源前置 -> info
    - 附每个关键事件的"支撑度"support = 有来源前置数 / 前置总数
"""
from __future__ import annotations

from .kb import NarrativeKB
from .model import Report, Story, Violation


def check(story: Story) -> Report:
    kb = NarrativeKB(story)
    report = Report()

    for i, step in enumerate(kb.steps):
        e = step.event
        if not e.preconditions:
            continue

        unsourced = [p for p in e.preconditions if not kb.has_source(p, i)]
        support = (len(e.preconditions) - len(unsourced)) / len(e.preconditions)

        for p in unsourced:
            if e.key:
                report.violations.append(
                    Violation("warning", "causality", "DEUS_EX_MACHINA",
                              f"关键转折「{e.action}」的前提 {p} 无任何铺垫来源（机械降神）",
                              event_id=e.id)
                )
            else:
                report.violations.append(
                    Violation("info", "causality", "UNSUPPORTED_PRECONDITION",
                              f"「{e.action}」的前提 {p} 无铺垫来源",
                              event_id=e.id)
                )

        if e.key:
            report.violations.append(
                Violation("info", "causality", "SUPPORT_SCORE",
                          f"关键事件「{e.action}」的因果支撑度 = {support:.2f}",
                          event_id=e.id)
            )

    return report
