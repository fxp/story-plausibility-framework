"""NarrativeKB：叙事知识库 + 时间线/认知状态构建器（FRAN 第 3 层）。

负责把 Story 中的事件按时间排序，逐条应用后果，得到：
    - states:     每个时刻的客观事实快照
    - steps:      (事件, 执行前状态, 执行前认知) 三元组，供各检验器读取
    - knowledge:  每个角色的认知状态演化（单调增长，暂不建模遗忘）

认知更新规则（简化版）：
    - 执行者学到：自身 preconditions、observes、adds、deletes
    - 旁观者(observers)学到：observes、adds
    这是"合理信息可达性"的模型：角色只能依据自己已知的信息行动。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from .model import Character, Event, Fact, Story


@dataclass
class Step:
    """一次事件执行的前后快照。"""
    event: Event
    state_before: frozenset
    knowledge_before: dict[str, frozenset]
    state_after: frozenset


class NarrativeKB:
    def __init__(self, story: Story):
        self.story = story
        self.characters: dict[str, Character] = {c.name: c for c in story.characters}
        self.steps: list[Step] = []
        self.states: list[frozenset] = []
        self.knowledge: dict[str, set] = {
            c.name: set(c.initial_beliefs) for c in story.characters
        }
        self.event_index: dict[str, int] = {}
        self._build()

    # -- 构建 ---------------------------------------------------------------

    def _build(self) -> None:
        ordered = sorted(self.story.events, key=lambda e: e.time)
        self.event_index = {e.id: i for i, e in enumerate(ordered)}
        state: set = set(self.story.initial_facts)
        self.states = [frozenset(state)]

        for e in ordered:
            kb = {name: frozenset(k) for name, k in self.knowledge.items()}
            step = Step(e, frozenset(state), kb, frozenset(state))
            self.steps.append(step)

            # 应用后果
            for f in e.deletes:
                state.discard(f)
            for f in e.adds:
                state.add(f)
            self.states.append(frozenset(state))

            self._update_knowledge(e)

        # 修正 step.state_after（构建时是 before，重算为 after）
        for i, step in enumerate(self.steps):
            step.state_after = self.states[i + 1]

    def _update_knowledge(self, e: Event) -> None:
        # 执行者学到的东西
        if e.actor and e.actor in self.knowledge:
            k = self.knowledge[e.actor]
            k.update(e.preconditions)
            k.update(e.observes)
            k.update(e.adds)
            k.update(e.deletes)
        # 旁观者学到的东西
        for obs in e.observers:
            if obs in self.knowledge:
                k = self.knowledge[obs]
                k.update(e.observes)
                k.update(e.adds)

    # -- 查询 ---------------------------------------------------------------

    def facts_at(self, index: int) -> frozenset:
        """第 index 个事件执行后的客观事实（index=-1 表示最终状态）。"""
        return self.states[index]

    def knows(self, character: str, fact: Fact, before_step: Optional[int] = None) -> bool:
        """角色在某个 step 之前是否知道某事实（默认最终认知）。"""
        if before_step is None:
            return fact in self.knowledge.get(character, set())
        if 0 <= before_step < len(self.steps):
            return fact in self.steps[before_step].knowledge_before.get(character, frozenset())
        return False

    def source_of(self, fact: Fact, upto_index: int) -> Optional[Event]:
        """追溯某事实的来源：初始事实返回 None，否则返回首次添加它的事件。

        用于因果检验：判断一个关键事件的前置条件是否有"铺垫来源"。
        """
        if fact in self.states[0]:
            return None  # 初始事实，视为世界设定，无需铺垫
        for i, step in enumerate(self.steps):
            if i >= upto_index:
                break
            if fact in step.event.adds:
                return step.event
        return "UNSOURCED"  # type: ignore[return-value]  # 无来源

    def has_source(self, fact: Fact, upto_index: int) -> bool:
        return self.source_of(fact, upto_index) != "UNSOURCED"

    def source_step(self, fact: Fact, upto_index: int) -> int:
        """返回首次添加 fact 的事件在 steps 中的下标；初始事实返回 -1；无来源返回 -2。"""
        if fact in self.states[0]:
            return -1  # 初始设定
        for i, step in enumerate(self.steps):
            if i >= upto_index:
                break
            if fact in step.event.adds:
                return i
        return -2  # 无来源

    def first_source_step(self, fact: Fact) -> int:
        """在整个时间线上首次添加 fact 的事件下标；初始事实 -1；从未出现 -2。

        用于时间悖论检验：若某事件依赖的事实要到"更晚"才首次出现，即为因果倒置。
        """
        if fact in self.states[0]:
            return -1
        for i, step in enumerate(self.steps):
            if fact in step.event.adds:
                return i
        return -2
