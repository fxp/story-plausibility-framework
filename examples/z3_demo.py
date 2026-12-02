"""示例 3：数值/时间约束检验（Z3）。

演示两类检验：

1. 数值资源不变式违反：
   法师爱丽丝初始法力 5，依次施放"火球术"（-3）与"陨石术"（-4），
   法力变为 -2，违反不变式 mana >= 0 -> INVARIANT_VIOLATION。

2. 时间悖论（因果倒置）：
   事件 e3 依赖 has(alice, sword)，而剑要到更晚的 e4 才获得 -> TEMPORAL_PARADOX。

预期输出：❌ 不自洽，报告逐条定位数值不变式违反与时间悖论。
"""
from narrative_framework import (
    Character, Event, F, MutexAxiom, Resource, ResourceEffect, Story, verdict,
)


def build_story() -> Story:
    alice = Character(
        name="alice",
        desires=["屠龙"],
        capabilities=["施法·火球术", "施法·陨石术", "挥剑", "获取"],
        initial_beliefs=[],
    )

    story = Story(
        title="法师屠龙记（数值/时间约束）",
        characters=[alice],
        initial_facts=[F("alive", "alice"), F("alive", "dragon")],
        axioms=[
            MutexAxiom("生死互斥", [F("alive", "dragon"), F("dead", "dragon")]),
        ],
        irreversible=[F("dead", "dragon")],
        resources=[Resource(name="mana", initial=5, min_value=0)],
        resource_effects=[
            ResourceEffect(event_id="e1", resource="mana", delta=-3),
            ResourceEffect(event_id="e2", resource="mana", delta=-4),
        ],
        events=[
            Event(
                id="e1", action="施法·火球术", actor="alice", time=1,
                preconditions=[F("alive", "dragon")],
                adds=[F("damage", "dragon")],
                goal="屠龙",
            ),
            Event(
                id="e2", action="施法·陨石术", actor="alice", time=2,
                preconditions=[F("damage", "dragon")],
                adds=[F("dead", "dragon")],
                deletes=[F("alive", "dragon")],
                goal="屠龙",
            ),
            # 时间悖论：依赖 has(alice, sword)，但剑要到 e4 才获得
            Event(
                id="e3", action="挥剑", actor="alice", time=3,
                preconditions=[F("has", "alice", "sword")],
                adds=[F("swung", "sword")],
                goal="屠龙",
            ),
            Event(
                id="e4", action="获取", actor="alice", time=4,
                preconditions=[],
                adds=[F("has", "alice", "sword")],
                goal="屠龙",
            ),
        ],
    )
    return story


if __name__ == "__main__":
    print(verdict(build_story()))
