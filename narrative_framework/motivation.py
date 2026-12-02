"""动机合理性检验器（Motivation Checker）—— 对应 FRAN 第 4 层 ③。

基于 BDI（Belief-Desire-Intention）模型检验每个由角色执行的事件：
    1. 执行者是否存在（error）
    2. 动作是否属于该角色能力 capabilities（warning）
    3. 行动是否有对应欲望（desires）支撑（关键事件缺动机 -> warning，普通 -> info）
    4. （规划器）若给出了 goal_fact，验证从当前状态经其能力模板是否能达成
       该目标（不可达 -> warning）

规划器为 BFS 可达性搜索：从当前状态出发，反复应用角色可用的 ActionTemplate，
看能否到达 goal_fact。这是"角色是否开了挂"的形式化判据。
"""
from __future__ import annotations

from collections import deque

from .kb import NarrativeKB
from .model import ActionTemplate, Character, Fact, Report, Story, Violation


def _plan_exists(character: Character, start: frozenset,
                 goal: Fact, templates: list[ActionTemplate]) -> bool:
    """BFS 可达性：角色从 start 出发能否经其能力模板达成 goal。"""
    usable = [t for t in templates if t.capability in character.capabilities]
    frontier = deque([frozenset(start)])
    seen = {frozenset(start)}
    while frontier:
        state = frontier.popleft()
        if goal in state:
            return True
        for t in usable:
            if all(p in state for p in t.preconditions):
                nxt = set(state)
                for d in t.deletes:
                    nxt.discard(d)
                for a in t.adds:
                    nxt.add(a)
                nxt = frozenset(nxt)
                if nxt not in seen:
                    seen.add(nxt)
                    frontier.append(nxt)
    return False


def check(story: Story) -> Report:
    kb = NarrativeKB(story)
    report = Report()

    for step in kb.steps:
        e = step.event
        if e.actor is None:
            continue  # 无主事件（天灾等），不做动机检验

        char = story.character(e.actor)
        if char is None:
            report.violations.append(
                Violation("error", "motivation", "UNKNOWN_ACTOR",
                          f"执行者「{e.actor}」未在角色表中定义",
                          event_id=e.id)
            )
            continue

        # 2. 能力检验
        if char.capabilities and e.action not in char.capabilities:
            report.violations.append(
                Violation("warning", "motivation", "NO_CAPABILITY",
                          f"角色「{e.actor}」不具备执行「{e.action}」的能力",
                          event_id=e.id)
            )

        # 3. 动机（欲望）检验
        if e.goal is None:
            msg = f"事件「{e.action}」缺少动机（goal 未标注）"
            report.violations.append(
                Violation("warning" if e.key else "info", "motivation",
                          "NO_GOAL", msg, event_id=e.id)
            )
        elif char.desires and e.goal not in char.desires:
            report.violations.append(
                Violation("warning", "motivation", "GOAL_MISMATCH",
                          f"「{e.action}」声称服务欲望「{e.goal}」，但该欲望不在角色「{e.actor}」的 desires 中",
                          event_id=e.id)
            )

        # 4. 规划可达性检验
        if e.goal_fact is not None and story.templates:
            reachable = _plan_exists(char, step.state_before, e.goal_fact, story.templates)
            if not reachable:
                report.violations.append(
                    Violation("warning", "motivation", "GOAL_UNREACHABLE",
                              f"角色「{e.actor}」的目标 {e.goal_fact} 在当前状态下经其能力不可达（疑似开挂）",
                              event_id=e.id)
                )

    return report
