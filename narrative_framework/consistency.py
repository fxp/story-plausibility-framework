"""一致性检验器（Consistency Checker）—— 对应 FRAN 第 4 层 ①。

检验两类硬伤：
    1. 公理违反：任意时刻的状态是否违反世界观公理（Mutex / Implication / 自定义）。
    2. 前置条件不满足：事件的执行前状态是否满足其 preconditions（否则 = 不可能的动作）。
此外对"删除不存在的事实""重复添加已存在事实"给出提示。

严重级别：
    公理违反 / 前置条件不满足 -> error（自洽性破坏，硬伤）
    删除不存在事实 -> warning
"""
from __future__ import annotations

from .kb import NarrativeKB
from .model import Report, Story, Violation


def check(story: Story) -> Report:
    kb = NarrativeKB(story)
    report = Report()

    # -- 0. 不可逆事实检验：已发生不可改变 ----------------------------------
    for fact in story.irreversible:
        present = False
        for idx, state in enumerate(kb.states):
            if fact in state:
                present = True
            elif present:
                report.violations.append(
                    Violation("error", "consistency", "IRREVERSIBLE_VIOLATION",
                              f"不可逆事实 {fact} 在状态 #{idx} 被推翻（已发生不可改变）")
                )
                present = False

    # -- 1. 公理检验：对每个状态快照逐个检查 -------------------------------
    for idx, state in enumerate(kb.states):
        for axiom in story.axioms:
            for msg in axiom.violations(state):
                report.violations.append(
                    Violation("error", "consistency", "AXIOM_VIOLATION",
                              f"{msg}（状态快照 #{idx}）")
                )

    # -- 2. 事件前置条件 / 后果一致性 -------------------------------------
    for step in kb.steps:
        e = step.event
        state = step.state_before

        for p in e.preconditions:
            if p not in state:
                report.violations.append(
                    Violation("error", "consistency", "PRECONDITION_UNMET",
                              f"执行「{e.action}」时前置条件 {p} 不成立",
                              event_id=e.id)
                )

        for d in e.deletes:
            if d not in state:
                report.violations.append(
                    Violation("warning", "consistency", "DELETE_ABSENT",
                              f"试图移除本不存在的事实 {d}",
                              event_id=e.id)
                )

        for a in e.adds:
            if a in state:
                report.violations.append(
                    Violation("info", "consistency", "ADD_REDUNDANT",
                              f"添加已存在的事实 {a}（冗余）",
                              event_id=e.id)
                )

    return report
